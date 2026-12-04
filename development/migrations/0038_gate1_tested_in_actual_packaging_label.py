from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('development', '0037_gate1_storage_temperature'),
    ]

    operations = [
        migrations.AlterField(
            model_name='gate1',
            name='tested_in_actual_packaging',
            field=models.CharField(blank=True, max_length=200, null=True, verbose_name='Савлагаанд хадгалалтын үеийн чанарын шалгалт хийсэн эсэх'),
        ),
    ]
