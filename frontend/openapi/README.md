# OpenAPI

`openapi.json` — контракт-скелет API базы знаний: эндпоинты документов, поиска и ответа `/ask` с цитатами. Он нужен, чтобы фронтенд и генератор клиента можно было проверить до появления реальной спецификации.

## Реальная спецификация

FastAPI отдаёт её по адресу `http://<host>:8000/openapi.json`. Два способа подключить:

```powershell
# 1. Сохранить в этот файл
curl.exe http://localhost:8000/openapi.json -o openapi/openapi.json
npm run api:generate

# 2. Или сгенерировать сразу с URL, не коммитя спецификацию
$env:OPENAPI_INPUT = "http://192.168.1.50:8000/openapi.json"
npm run api:generate
```

`OPENAPI_INPUT` принимает путь или URL. После генерации просмотрите диф в `lib/sdk/generated` и поправьте мапперы в `lib/sdk/mapping.ts` под фактические поля. Подробно — в [`../notes/14-api-client.md`](../notes/14-api-client.md).
