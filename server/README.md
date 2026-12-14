# API кабинета aktuality.ru

Код: `server/admin-fn` (Python 3.12, Yandex Cloud Functions, точка входа `index.handler`). В бакет сайта не выкладывается.

## Что уже создано (папка aktualiti b1gh0pkpilnf4jds48cp)
- сервисный аккаунт aktuality-admin ajesrbmr434gqb79qd9u
- приватный бакет aktuality-admin-data (пользователи, сессии, статьи)
- API Gateway aktuality-admin d5d1betb4qraln5a5q1e
- сертификат api-aktuality-ru-cert fpqdnfth37ihiehp4d7r (выпущен), DNS: api.aktuality.ru CNAME на шлюз

## Чего не хватает, чтобы включить
1. Квота облака: serverless.functions.count 10/10 и serverless.apiGatewaysDomains исчерпаны.
2. Права для ajesrbmr434gqb79qd9u (выдаёт админ облака):
   - storage.editor на бакеты aktuality.ru и aktuality-admin-data;
   - lockbox.payloadViewer на секрет metrika-oauth (e6qm1cm74cll0hhvh5va);
   - functions.functionInvoker на новую функцию (для шлюза).

## Включение
```
yc serverless function create --folder-id b1gh0pkpilnf4jds48cp --name aktuality-admin
yc serverless function version create --function-name aktuality-admin --folder-id b1gh0pkpilnf4jds48cp \
  --runtime python312 --entrypoint index.handler --memory 256m --execution-timeout 30s \
  --source-path server/admin-fn --service-account-id ajesrbmr434gqb79qd9u \
  --environment DATA_BUCKET=aktuality-admin-data,SITE_BUCKET=aktuality.ru \
  --secret id=e6qm1cm74cll0hhvh5va,key=token,environment-variable=METRIKA_TOKEN
yc serverless api-gateway add-domain --id d5d1betb4qraln5a5q1e --domain api.aktuality.ru --certificate-id fpqdnfth37ihiehp4d7r
```
Спецификация шлюза: путь `/{proxy+}`, `x-yc-apigateway-any-method`, интеграция `cloud_functions` с `service_account_id: ajesrbmr434gqb79qd9u`.

Ссылки для установки пароля: `/workspace/aktualiti/admin-tools/setup-link.py <login> "<Имя>"` (пишет в admin-setup-links.txt, chmod 600).
Локальный стенд: `STORE=local STORE_ROOT=/tmp/akt-local python3 admin-tools/devserver.py`, сквозная проверка: `admin-tools/e2e.py`.
