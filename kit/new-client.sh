#!/usr/bin/env bash
# Заготовка: облачные ресурсы для нового клиента (сайт в бакете + кабинет на функции).
# Основано на /workspace/aktualiti/deploy-yandex.sh и site/server/README.md.
# По умолчанию НИЧЕГО не создаёт, только печатает команды (PLAN).
# Запуск с созданием: ./new-client.sh --apply   (только после «да» Павла на создание ресурсов и права)
# Секреты в скрипте не хранятся: токен Метрики берётся из Lockbox по имени секрета.
set -euo pipefail

# ---------- параметры клиента (заполнить) ----------
CLIENT="<client>"                 # короткое имя, например td-sintez
DOMAIN="<domain>"                 # домен сайта, он же имя бакета сайта
FOLDER_ID="<folder-id>"           # папка в облаке (нашем или клиента)
YC_PROFILE="<yc-profile>"         # профиль yc с правами на эту папку
SITE_SRC="<path-to-site>"         # папка со статикой сайта клиента
CABINET_SRC="<path-to-admin-fn>"  # копия server/admin-fn под клиента
METRIKA_COUNTER="<counter-id>"    # номер счётчика Метрики клиента
METRIKA_SECRET_NAME="<lockbox-secret-name>"  # имя секрета Lockbox с токеном Метрики
ANALYTICS_START="<YYYY-MM-DD>"
# ---------------------------------------------------

MODE=plan; [ "${1:-}" = "--apply" ] && MODE=apply
YC="yc --profile $YC_PROFILE --folder-id $FOLDER_ID"
SITE_BUCKET="$DOMAIN"; DATA_BUCKET="${CLIENT}-admin-data"
SA_NAME="${CLIENT}-admin"; FN_NAME="${CLIENT}-admin"; GW_NAME="${CLIENT}-admin"

run() { if [ "$MODE" = plan ]; then printf '  %s' "$*"; echo; else "$@"; fi; }
step() { echo; echo "== $*"; }

if [[ "$CLIENT$DOMAIN$FOLDER_ID" == *"<"* ]]; then echo "Заполни параметры клиента в начале скрипта."; [ "$MODE" = apply ] && exit 2; fi
echo "Режим: $MODE"

step "1. Сервисный аккаунт"
run $YC iam service-account create --name "$SA_NAME"
# Права storage.editor на бакеты, lockbox.payloadViewer на секрет, functions.functionInvoker выдаёт администратор облака.

step "2. Бакет сайта (публичное чтение, хостинг статики)"
run $YC storage bucket create --name "$SITE_BUCKET" --public-read
run $YC storage bucket update --name "$SITE_BUCKET" --website-settings '{"index":"index.html","error":"index.html"}'

step "3. Закрытый бакет данных кабинета"
run $YC storage bucket create --name "$DATA_BUCKET"

step "4. Статика сайта"
echo "  Загрузить $SITE_SRC в s3://$SITE_BUCKET по образцу deploy-yandex.sh (html/xml/json: no-cache; css/js/img: max-age=604800; шрифты: immutable)."

step "5. Функция кабинета"
run $YC serverless function create --name "$FN_NAME"
run $YC serverless function version create --function-name "$FN_NAME" \
  --runtime python312 --entrypoint index.handler --memory 512m --execution-timeout 60s \
  --source-path "$CABINET_SRC" --service-account-name "$SA_NAME" \
  --environment "DATA_BUCKET=$DATA_BUCKET,SITE_BUCKET=$SITE_BUCKET,METRIKA_COUNTER=$METRIKA_COUNTER,ANALYTICS_START=$ANALYTICS_START" \
  --secret "name=$METRIKA_SECRET_NAME,key=token,environment-variable=METRIKA_TOKEN"

step "6. API Gateway"
echo "  Подготовить gateway-$CLIENT.yaml по образцу server/gateway-admin.yaml (подставить id функции и сервисного аккаунта)."
run $YC serverless api-gateway create --name "$GW_NAME" --spec "gateway-$CLIENT.yaml"

step "7. Сертификат Let's Encrypt"
run $YC certificate-manager certificate request --name "$CLIENT-cert" --domains "$DOMAIN" --domains "www.$DOMAIN" --challenge dns

step "8. DNS"
echo "  Зона DNS для $DOMAIN: записи для проверки сертификата, домен на бакет сайта, api.$DOMAIN CNAME на шлюз."

step "9. Метрика и пользователи кабинета"
echo "  Вписать номер счётчика в страницы; создать логины и ссылки установки пароля (admin-tools/setup-link.py)."

step "10. Проверка"
echo "  Открыть https://$DOMAIN, кабинет https://$DOMAIN/admin, отправить тестовую заявку."
echo; echo "Готово ($MODE)."
