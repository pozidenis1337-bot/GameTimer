# Game Timer — сборка Windows-установщика

Пользователю нужен только **GameTimerSetup.exe**. Python и среда разработки на его компьютере не требуются.

## Сборка вручную (Windows)
1. Установите Python 3.11+ и Inno Setup 6 или 7.
2. Запустите `build.bat` двойным щелчком.
3. Готовый установщик появится в `release/GameTimerSetup.exe`.

## Автоматическая сборка GitHub
После каждого push в main GitHub Actions собирает установщик и публикует его как артефакт запуска workflow.
Чтобы выпустить версию и обновить встроенный механизм обновления:
1. Увеличьте APP_VERSION в `ИП.py` и MyAppVersion в `installer/GameTimer.iss` одинаково.
2. Отправьте изменения в main.
3. Создайте и отправьте тег, например: `git tag v1.0.1` и `git push origin v1.0.1`.
4. Workflow соберёт EXE, SHA-256 и создаст GitHub Release. Приложение ищет актив в GitHub Release с именем GameTimerSetup.exe и соседний GameTimerSetup.exe.sha256.

## Данные пользователя
Статистика и настройки находятся в %USERPROFILE%\.game_time_tracker. Установщик не удаляет эту папку при обновлении или деинсталляции.

## Примечание
Сборка выполняется на Windows runner. В репозитории хранится исходный код и сценарии; пользователь скачивает только установщик из Releases.
