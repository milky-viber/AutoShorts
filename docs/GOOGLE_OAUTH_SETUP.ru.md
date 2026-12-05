<p align="right">
  <a href="GOOGLE_OAUTH_SETUP.md">🇬🇧 English</a> | <strong>🇷🇺 Русский</strong>
</p>

# Настройка Google Cloud & YouTube Data API v3 (OAuth 2.0)

Этот гайд объясняет, как создать своё приложение в Google Cloud Console, получить файл `client_secret.json` и подключить YouTube-каналы к `youtube-uploader` и дашборду **AutoShorts**.

> **Важно:** `client_secret.json` и папка `youtube-uploader/storage/` (где хранятся OAuth-токены подключённых каналов) **никогда** не должны попадать в Git. Они уже добавлены в `.gitignore`.

---

## Шаг 1. Создай проект в Google Cloud Console

1. Открой [Google Cloud Console](https://console.cloud.google.com/).
2. В верхней панели нажми на селектор проектов → **New Project** (Новый проект).
3. Введи название (например, `AutoShorts-Uploader`) и нажми **Create**.
4. Выбери созданный проект в верхней панели.

---

## Шаг 2. Включи YouTube Data API v3

1. В левом меню перейди в **APIs & Services → Library** (Библиотека).
2. Найди в поиске **YouTube Data API v3**.
3. Открой карточку API и нажми **Enable** (Включить).

---

## Шаг 3. Настрой OAuth Consent Screen (Экран согласия)

1. Перейди в **APIs & Services → OAuth consent screen** (или **Google Auth Platform → Overview / Branding**).
2. Выбери тип аудитории **External** (Внешнее) и нажми **Create / Get Started**.
3. Заполни обязательные поля:
   - **App name:** `AutoShorts` (или любое удобное имя).
   - **User support email:** твой Google email.
   - **Developer contact information:** твой Google email.
4. Перейди в раздел **Data Access / Scopes** → нажми **Add or Remove Scopes** и добавь два разрешения:
   - `https://www.googleapis.com/auth/youtube.upload` — загрузка видео на YouTube;
   - `https://www.googleapis.com/auth/youtube.readonly` — чтение информации о канале (название, аватар, хэндл).
5. Перейди в раздел **Audience / Test users** → нажми **Add Users** и добавь **все Google-аккаунты (email)**, на которых находятся твои YouTube-каналы.
   - Пока приложение находится в статусе **Testing**, авторизоваться смогут только email-адреса из списка **Test users**.
   - *(Опционально)* В режиме `Testing` refresh-токены Google могут истекать через 7 дней; если понадобится бессрочная работа без повторного входа — нажми **Publish App** (для личного использования верификация Google не обязательна, достаточно пройти предупреждение «Приложение не проверено» при входе).

---

## Шаг 4. Создай OAuth 2.0 Client ID и скачай `client_secret.json`

1. Перейди в **APIs & Services → Credentials** (или **Google Auth Platform → Clients**).
2. Нажми **+ Create Credentials → OAuth client ID**.
3. Выбери **Application type:** **Web application** (Веб-приложение).
4. Введи имя, например `AutoShorts Local`.
5. В блоке **Authorized redirect URIs** добавь оба локальных адреса:
   ```text
   http://localhost:8000/api/auth/callback
   http://127.0.0.1:8000/api/auth/callback
   ```
6. Нажми **Create**.
7. В появившемся окне нажми **Download JSON** — скачается файл вида `client_secret_....json`.
8. Переименуй его в **`client_secret.json`** и положи в папку `youtube-uploader/`:
   ```text
   AutoShorts/
   └── youtube-uploader/
       └── client_secret.json
   ```

---

## Шаг 5. Подключи YouTube-канал

1. Запусти проект командой:
   ```bash
   ./scripts/start_all.sh
   ```
2. Открой в браузере YouTube Uploader: [http://localhost:8000](http://localhost:8000) (или дашборд AutoShorts на [http://localhost:5173](http://localhost:5173)).
3. Нажми **Подключить YouTube-аккаунт / Add Account**.
4. Войди в нужный Google-аккаунт (из списка **Test users**) и выбери нужный YouTube-канал.
   - Если Google покажет экран *«Google hasn't verified this app»* («Приложение не проверено Google»), нажми **Advanced → Go to AutoShorts (unsafe)** → **Continue**.
5. После редиректа обратно на `localhost:8000` канал появится в списке, а его токен сохранится локально в `youtube-uploader/storage/accounts/`.

---

## Частые ошибки

| Ошибка | Причина и решение |
| --- | --- |
| `Error 400: redirect_uri_mismatch` | В **Authorized redirect URIs** не добавлен точный URL (`http://localhost:8000/api/auth/callback` или `http://127.0.0.1:8000/api/auth/callback`). Проверь `localhost` vs `127.0.0.1` и порт `8000`. |
| `Error 403: access_denied` | Email аккаунта не добавлен в **Test users** на шаге 3. |
| `Файл client_secret.json не найден` | Файл лежит не в `youtube-uploader/client_secret.json` или имеет другое имя. |
| `quotaExceeded` | Исчерпана дневная квота YouTube Data API v3 (по умолчанию 10 000 единиц/сутки, одна загрузка видео ≈ 1 600 единиц, т.е. ~6 видео в день на проект). |
