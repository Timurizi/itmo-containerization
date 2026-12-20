# ЛР 3. Nextcloud и PostgreSQL в Kubernetes

На Mac развернули Nextcloud и PostgreSQL в одноузловом кластере Docker Desktop с Kubernetes v1.31.4. В пространстве имён `lab3` у каждого приложения одна реплика. Nextcloud подключается к базе по адресу `postgres-service:5432`.

## 1. Подготовка кластера

В Docker Desktop включите Kubernetes с Kubeadm. Все команды выполняйте в одном терминале из корня репозитория. Перед развёртыванием дождитесь статуса узла `Ready`.

```bash
kubectl --context docker-desktop get nodes
./lab3/scripts/init-secrets.sh
kubectl_lab3() { kubectl --context docker-desktop -n lab3 "$@"; }
```

[Скрипт](scripts/init-secrets.sh) создаёт два файла с учётными данными в `lab3/secrets/`. 

## 2. Устройство кластера

| Ресурс | Назначение |
| --- | --- |
| [PostgreSQL](postgres.yaml) | В ConfigMap осталась только переменная `POSTGRES_DB`. Внутренний Service типа ClusterIP принимает подключения на порту 5432. PostgreSQL хранит данные в томе `emptyDir`. |
| [Nextcloud](nextcloud.yaml) | В ConfigMap вынесли `POSTGRES_HOST`, `POSTGRES_DB`, `NEXTCLOUD_ADMIN_USER`, `NEXTCLOUD_TRUSTED_DOMAINS`, `NEXTCLOUD_UPDATE` и `ALLOW_EMPTY_PASSWORD`. Service типа NodePort направляет запросы с порта 31080 узла на порт 80 контейнера. |
| [Kustomize](kustomization.yaml) и [Namespace](namespace.yaml) | Kustomize создаёт два Secret из файлов, указанных в `secretGenerator`. Каждое приложение получает `POSTGRES_USER` и `POSTGRES_PASSWORD` из своего Secret. |

## 3. Развёртывание

```bash
kubectl --context docker-desktop apply -k lab3
kubectl_lab3 rollout status deployment/postgres --timeout=10m
kubectl_lab3 rollout status deployment/nextcloud --timeout=20m
kubectl_lab3 get deploy,svc,cm,secret
kubectl_lab3 describe secret | grep -E '^(Name:|POSTGRES_|NEXTCLOUD_)'
```

Оба деплоя достигли `READY 1/1`. Команда `describe` показала имена ключей и размеры значений Secret без самих паролей.

![Узел docker-desktop, Deployment, Service, ConfigMap и ключи двух Secret](evidence/cluster.jpg)

```bash
kubectl_lab3 get pods
kubectl_lab3 describe deployment/nextcloud | grep -E 'Liveness:|Readiness:|Startup:'
kubectl_lab3 logs deployment/nextcloud -c nextcloud | grep -i 'successfully installed'
kubectl_lab3 exec deployment/nextcloud -c nextcloud -- \
  su -s /bin/sh -c 'php occ config:system:get dbtype' www-data
```

Обе поды работали без перезапусков. В журнале есть запись об успешной установке Nextcloud. Команда `occ` вернула тип базы `pgsql`. Startup даёт приложению время на запуск. Liveness проверяет TCP-порт 80 каждые 20 секунд. Readiness запрашивает `/status.php` каждые 10 секунд и определяет готовность Pod принимать трафик.

![Готовность Pod, три пробы Nextcloud, журнал установки и тип базы pgsql](evidence/probes.jpg)

## 4. Проверка Nextcloud

Первая команда копирует пароль в буфер обмена. Вторая запускает проброс порта.

```bash
sed -n 's/^NEXTCLOUD_ADMIN_PASSWORD=//p' lab3/secrets/nextcloud.env | tr -d '\n' | pbcopy
kubectl_lab3 port-forward service/nextcloud 18092:80
```

Откройте [Nextcloud](http://127.0.0.1:18092/) и войдите под именем `labadmin`. В разделе «Файлы» появились папки Documents, Photos и Templates. Для остановки проброса порта нажмите Ctrl+C.

![Папки пользователя в разделе All files после входа в Nextcloud](evidence/files.jpg)

## Ответы на контрольные вопросы

**1. Важен ли порядок создания объектов?** Пространство имён нужно создать первым. Service и Deployment можно создавать в любом порядке. Service выбирает Pod по меткам. Пока нет обязательной ConfigMap или Secret, контейнер не запустится. В [примере](examples/order.yaml) без ConfigMap `prerequisite` возникает `CreateContainerConfigError`. После её создания с `MARKER=present` kubelet повторит запуск.

**2. Что произойдёт при масштабировании PostgreSQL с одной реплики до нуля и обратно?** При уменьшении числа реплик до нуля Kubernetes удалил Pod вместе с томом `emptyDir`. Новый Pod получил прежние учётные данные, но PostgreSQL создал пустую базу. До эксперимента команда `\dt oc_users` находила таблицу пользователей, после возврата одной реплики уже нет.

![Таблица oc_users до масштабирования, ноль реплик и отсутствие таблицы после запуска нового Pod](evidence/scaling.jpg)

Повторный вход не получился. Новый Pod PostgreSQL был готов (`1/1`), но в базе не осталось таблиц Nextcloud. Прежний Pod приложения остался в `Running` с готовностью `0/1`. Запрос к `/login` внутри Pod вернул HTTP 500. Чтобы сохранить данные при замене Pod, можно подключить постоянный том через PersistentVolumeClaim.

![Состояние обоих Pod после замены базы и ответ Login HTTP 500](evidence/login.jpg)
