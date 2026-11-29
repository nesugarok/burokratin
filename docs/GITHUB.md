# Публикация репозитория

На github.com создайте пустой репозиторий (без README и лицензии). Если конкурс допускает приватный репозиторий, сначала выберите Private; предоставьте доступ экспертам согласно требованиям конкурса. Не включайте материалы кейса и результаты обработки без разрешения.

В терминале из папки с app.py:

```powershell
git init
git add .
git status
git commit -m "Burokratin 1.0: competition release"
git branch -M main
git remote add origin https://github.com/YOUR-LOGIN/burokratin.git
git push -u origin main
```

Если origin уже существует, используйте `git remote -v` и при необходимости `git remote set-url origin ...`. Замените YOUR-LOGIN на свой логин. Если Git запросит имя и email, настройте их через git config. Проверьте, что в списке staged отсутствуют .venv, ключи, входные материалы и результаты. Проверьте вкладку Actions после загрузки. Лицензию определяет команда; автоматически она не назначена.
