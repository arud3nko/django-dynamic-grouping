# django-dynamic-grouping

[English](#english) · [Русский](#russian)

## English

Group Django model instances by custom Python rules.

### How it works

When an instance of a registered model is saved, the library checks its rules and stores group membership for the target object. A rule can return the source object or another saved object, along with a group key. A profile requires either all enabled rules (`ALL`) or at least one (`ANY`) to match the same target.

### Setup

Requires Python 3.10+ and Django from 4.2 to 6.0 with a compatible Python version.

1. With Git installed, install directly from GitHub with `python -m pip install "git+https://github.com/arud3nko/django-dynamic-grouping.git"`.
2. Enable `django.contrib.contenttypes` and `grouping.apps.GroupingConfig` in `INSTALLED_APPS`, then run `python manage.py migrate`.
3. Implement a `BaseGroupingRule`. In `AppConfig.ready()`, call `grouping_rules.register(rule)` and `grouping.register(SourceModel, include_rules=[rule.rule_name])`.
4. Create a `GroupingProfile` for the target model and a `GroupingFeature` for each rule with its source model and parameters.

[Example rule](examples/rules.py) · [MIT License](LICENSE)

<a id="russian"></a>

## Русский

Группируйте объекты Django-моделей по своим правилам на Python.

### Как это работает

При сохранении объекта зарегистрированной модели библиотека проверяет правила и записывает, в какие группы входит целевой объект. Правило может вернуть исходный объект или другой сохранённый объект, а также ключ группы. Профиль требует, чтобы для одного целевого объекта сработали все включённые правила (`ALL`) или хотя бы одно (`ANY`).

### Подключение

Требуются Python 3.10+ и Django от 4.2 до 6.0 с совместимой версией Python.

1. Убедитесь, что Git установлен, и установите пакет напрямую из GitHub командой `python -m pip install "git+https://github.com/arud3nko/django-dynamic-grouping.git"`.
2. Добавьте `django.contrib.contenttypes` и `grouping.apps.GroupingConfig` в `INSTALLED_APPS`, затем выполните `python manage.py migrate`.
3. Реализуйте `BaseGroupingRule`. В `AppConfig.ready()` вызовите `grouping_rules.register(rule)` и `grouping.register(SourceModel, include_rules=[rule.rule_name])`.
4. Создайте `GroupingProfile` для целевой модели и `GroupingFeature` для каждого правила, указав исходную модель и параметры.

[Пример правила](examples/rules.py) · [Лицензия MIT](LICENSE)
