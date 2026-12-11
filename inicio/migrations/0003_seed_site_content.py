import json
from pathlib import Path

from django.db import migrations


def load_initial_content(apps, schema_editor):
    database = schema_editor.connection.alias
    app_dir = Path(__file__).resolve().parents[1]
    fixture_path = app_dir / 'fixtures' / 'site_content.json'
    fixtures = json.loads(fixture_path.read_text(encoding='utf-8'))
    model_names = {
        'capitulo': 'Capitulo',
        'categoriauniverso': 'CategoriaUniverso',
        'registrouniverso': 'RegistroUniverso',
        'documento': 'Documento',
        'categoriagaleria': 'CategoriaGaleria',
        'imagemgaleria': 'ImagemGaleria',
    }
    natural_keys = {
        'capitulo': ('formato', 'numero'),
        'categoriauniverso': ('slug',),
        'registrouniverso': ('categoria_id', 'nome'),
        'documento': ('slug',),
        'categoriagaleria': ('slug',),
        'imagemgaleria': ('categoria_id', 'identificacao'),
    }
    category_ids = {}

    for fixture in fixtures:
        label = fixture['model'].split('.', 1)[1]
        model = apps.get_model('inicio', model_names[label])
        fields = fixture['fields'].copy()
        if label in ('registrouniverso', 'imagemgaleria'):
            category_label = (
                'categoriauniverso' if label == 'registrouniverso'
                else 'categoriagaleria'
            )
            fields['categoria_id'] = category_ids[(category_label, fields.pop('categoria'))]
        lookup = {key: fields[key] for key in natural_keys[label]}
        obj, created = model.objects.using(database).get_or_create(
            **lookup,
            defaults=fields,
        )
        if label in ('categoriauniverso', 'categoriagaleria'):
            category_ids[(label, fixture['pk'])] = obj.pk


class Migration(migrations.Migration):
    dependencies = [
        ('inicio', '0002_content_management'),
    ]

    operations = [
        migrations.RunPython(load_initial_content, migrations.RunPython.noop),
    ]
