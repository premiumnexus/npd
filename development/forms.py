from django import forms
from .models import Food, Ingredient, Supplier, RecipeLine

LABELS = {
    'name':'Нэр','category':'Ангилал','brief':'Товч танилцуулга',
    'owner':'Хариуцагч','due':'Дуусах огноо','batch_units':'Нэг багцын бүтээгдэхүүний тоо',
    'yield_percent':'Гарц (%)','packaging':'Нэгжийн сав баглаа боодлын зардал',
    'labor':'Нэгжийн хөдөлмөрийн зардал','overhead':'Нэгжийн нэмэгдэл зардал',
    'selling_price':'Борлуулах үнэ','contact':'Холбоо барих мэдээлэл',
    'supplier':'Нийлүүлэгч','unit':'Хэмжих нэгж','price':'Нэгжийн үнэ (₮)',
    'ingredient':'Орц','quantity':'Нэг багцад орох хэмжээ',
    'production_date':'Үйлдвэрлэхээр төлөвлөсөн огноо',
    'market_launch_date':'Зах зээлд гарсан бодит огноо',
}

class MongolianModelForm(forms.ModelForm):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        for name,field in self.fields.items():
            field.label = LABELS.get(name,field.label)
        if 'unit' in self.fields:
            self.fields['unit'].choices = [('', '---------'),('kg','кг'),('L','л'),('each','ширхэг')]

class SupplierForm(MongolianModelForm):
    class Meta:
        model = Supplier
        fields = ['name','contact']

class IngredientForm(MongolianModelForm):
    class Meta:
        model = Ingredient
        fields = ['name','supplier','unit','price']

class Gate1LineForm(MongolianModelForm):
    gross_grams=forms.DecimalField(min_value=0,max_digits=15,decimal_places=3,required=False)
    class Meta:
        model=RecipeLine
        fields=['ingredient','gross_grams','unit_price']
    def __init__(self,*args,**kwargs):
        stage=kwargs.pop('stage','gate1')
        super().__init__(*args,**kwargs)
        self.fields['ingredient'].queryset=Ingredient.objects.filter(unit='kg')
        import json
        self.fields['ingredient'].widget.attrs['data-prices']=json.dumps({str(item.pk):str(item.price) for item in self.fields['ingredient'].queryset})
        from django.urls import reverse
        from .dropdown_widgets import AddableSelect
        ingredient = self.fields['ingredient']
        ingredient.widget = AddableSelect(attrs=ingredient.widget.attrs, choices=ingredient.choices)
        ingredient.widget.attrs.update({'data-options-url': reverse('add_dropdown_option'),
            'data-option-stage': stage, 'data-option-field': 'recipe_ingredient'})
        if stage == 'gate1':
            ingredient.widget.attrs['data-searchable-select']=''
        self.fields['unit_price'].required=False
        self.fields['gross_grams'].label='Нэг бүтээгдэхүүнд орох бохир жин (г)'
        self.fields['unit_price'].label='Түүхий эдийн үнэ (₮ / кг)'
        self.fields['unit_price'].help_text='Хоосон бол орцын сангийн үнийг авна.'
        if self.instance.pk: self.initial['gross_grams']=self.instance.gross_grams
        for key in ['gross_grams','unit_price']:
            self.fields[key].widget.attrs['class']='costing-input'
    def clean(self):
        from decimal import Decimal,InvalidOperation
        data=super().clean()
        grams=data.get('gross_grams')
        # Older clients may still post the previous grams key or quantities in kg.
        if 'gross_grams' not in self.data:
            try:
                raw=self.data.get('net_grams')
                if raw is None and self.data.get('quantity') is not None:
                    raw=Decimal(self.data['quantity'])*1000
                grams=self.fields['gross_grams'].clean(raw)
            except (forms.ValidationError,InvalidOperation,ValueError,TypeError):
                self.add_error('gross_grams','Invalid quantity')
        data['gross_grams']=grams
        self.instance.quantity=(grams or Decimal(0))/1000
        if data.get('unit_price') is None and data.get('ingredient'):
            data['unit_price']=data['ingredient'].price
        return data

class Gate1PackagingForm(forms.ModelForm):
    class Meta:
        model=Food
        fields=['packaging']
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['packaging'].required=False
        self.fields['packaging'].label='Нэгжийн сав баглаа боодлын зардал (₮)'
        self.fields['packaging'].widget.attrs['class']='costing-input'
    def clean_packaging(self):
        from decimal import Decimal
        return self.cleaned_data.get('packaging') or Decimal(0)
