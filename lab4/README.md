# ЛР 4. Kubernetes для «Моих денег»

В Kubernetes развернули приложение из [ЛР 1](../lab1/) и прокси NGINX по схеме из ЛР 2. В пространстве имён `itmo-finance` работают два основных контейнера и один init-контейнер. NGINX принимает HTTP-запросы и WebSocket-соединения на порту 8080 и передаёт их по внутреннему адресу `dashboard:8501`.

## 1. Подготовка приложения

Для запуска нужен одноузловой кластер Docker Desktop с Kubeadm, доступом к локальным образам Docker и классом хранилища по умолчанию. Все команды выполняются из корня командного репозитория, где рядом находятся `lab1/` и `lab4/`.

```bash
kubectl --context docker-desktop get nodes
docker --context desktop-linux build -t itmo-finance-dashboard:lab ./lab1
```

Дождитесь статуса узла `Ready`. Контейнеры `dashboard` и `seed` используют один локальный образ с `imagePullPolicy: Never`. При ошибке `ErrImageNeverPull` проверьте тег и доступность образа на узле кластера.

## 2. Устройство кластера

| Ресурс | Назначение |
| --- | --- |
| [Deployment и Service dashboard](dashboard.yaml) | Сначала запускается `seed`, затем Streamlit. Внутренний Service направляет запросы на порт 8501. Пробы startup, readiness и liveness обращаются к `/_stcore/health`. |
| [Deployment и Service gateway](gateway.yaml) | NGINX принимает запросы на порту 8080. Liveness проверяет сам NGINX по `/gateway-health`, readiness проверяет доступность Streamlit через прокси. |
| [PVC finance-data](storage.yaml) | Том 64 МиБ в режиме ReadWriteOnce. Контейнер `seed` записывает выписку и настройки в `/data`, а приложение монтирует том только для чтения. Стратегия Recreate освобождает том перед заменой Pod. |
| [Kustomize](kustomization.yaml) и [Namespace](namespace.yaml) | Kustomize объединяет манифесты и создаёт три ConfigMap. В них хранятся путь к настройкам, [скрипт инициализации](config/seed.py) с [учебной выпиской](config/statement.csv) и [конфигурация NGINX](config/default.conf). |

Оба Service имеют тип `ClusterIP` и выбирают Pod по метке `app.kubernetes.io/name`. Дополнительная метка `app.kubernetes.io/part-of=finance-dashboard` объединяет проект, а `app.kubernetes.io/component` различает приложение (`application`) и прокси (`proxy`).

## 3. Развёртывание

```bash
kubectl --context docker-desktop apply -k lab4
kubectl --context docker-desktop -n itmo-finance rollout status deployment/dashboard --timeout=300s
kubectl --context docker-desktop -n itmo-finance rollout status deployment/gateway --timeout=300s
kubectl --context docker-desktop -n itmo-finance get deploy,pod,svc,pvc,cm
kubectl --context docker-desktop -n itmo-finance logs deployment/dashboard -c seed
```

При первом запуске `seed` создаёт `statement.csv` и `.finance_dashboard.json` в томе. При повторном запуске он сохраняет существующие файлы. Поэтому изменение исходного CSV в ConfigMap не перезаписывает данные на уже заполненном томе.

Оба Deployment достигли `READY 1/1`, оба Pod работали без перезапусков. Контейнер `seed` завершился с кодом 0. Ниже приведена сводка из [вывода kubectl и журнала проверок](evidence/kubectl.txt). Идентификатор образа в Pod совпал с результатом локальной сборки, а контрольная сумма выписки на томе совпала с исходным CSV.

![Сводка kubectl с состоянием двух Deployment, Pod, Service, init-контейнера и тома](evidence/cluster.jpg)

## 4. Проверка через NGINX

```bash
kubectl --context docker-desktop -n itmo-finance port-forward service/gateway 18084:8080
```

Оставьте процесс запущенным. Во втором терминале проверьте оба адреса.

```bash
curl -fsS http://127.0.0.1:18084/gateway-health
curl -fsS http://127.0.0.1:18084/_stcore/health
```

Оба запроса вернули `HTTP 200` и `ok`. Откройте [дашборд](http://127.0.0.1:18084/). Если при системной тёмной теме подписи плохо видны, выберите **⋮ → Light**. На снимках боковая панель свёрнута.

Приложение прочитало шесть операций из `statement.csv`. После вычета расходов и накоплений осталось 165 000 − 7 100 − 10 000 = **147 900 ₽**.

![Период выписки, число операций и четыре итоговых показателя](evidence/overview.jpg)

На вкладке «Обзор» расходы за январь и февраль составили 7 100 ₽. Перевод 10 000 ₽ в Финам Банк учтён отдельно как накопление.

![Доходы, расходы и накопления по месяцам и структура расходов](evidence/charts.jpg)

Во вкладке «Операции» видны все шесть записей. Поиск по слову «зарплата» после нажатия Enter оставил два поступления на 80 000 и 85 000 ₽.

![Шесть операций с датами, суммами, категориями и объяснениями](evidence/operations.jpg)

После закрытия вкладки проверьте журнал NGINX. Код `101 Switching Protocols` для `/_stcore/stream` подтверждает установку WebSocket-соединения через прокси.

```bash
kubectl --context docker-desktop -n itmo-finance logs deployment/gateway --tail=300 | grep 'GET /_stcore/stream' | tail -1
```

Для остановки проброса порта нажмите Ctrl+C в первом терминале. Приложение и том останутся в кластере.
