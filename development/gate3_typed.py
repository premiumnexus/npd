from datetime import date
from decimal import Decimal,InvalidOperation
from django import forms
from .gate0_rows import RowsField

ROOT_CAUSES=[('demand','Эрэлт'),('price','Үнэ'),('quality','Чанар'),('availability','Бэлэн байдал'),('supply','Нийлүүлэлт'),('marketing','Маркетинг'),('other','Бусад')]
LESSON_TAGS=[('ingredient','Орц'),('format','Формат'),('vendor','Нийлүүлэгч'),('issue','Асуудал')]
LESSON_KINDS=[('continue','Үргэлжлүүлэх'),('stop','Зогсоох'),('change','Өөрчлөх')]
DECISIONS=[('expand','Өргөжүүлэх'),('continue','Хэвээр үргэлжлүүлэх'),('improve','Сайжруулах'),('remove','Хасах')]
COMPLAINT_TYPES=[('taste','Амт'),('foreign_body','Гадны биет'),('spoiled','Муудсан'),('weight','Жин'),('packaging','Савлагаа'),('other','Бусад')]


def prior_status_issue(food):
    if not food: return False
    from .gate2 import initial_brief as gate2_data
    from .gate2_typed import Gate2Form
    from .launch import achievement,writeoff_status
    launch=gate2_data(food)
    if any(launch.get(key) in ('Amber','Red') for key in ('cogs_status','invoice_price_status','overall_cost_status')):
        return True
    targets=Gate2Form(initial=launch,food=food).initial
    for checkpoint in food.launch_checkpoints.all():
        if checkpoint.sample_result in ('conditional','outside') or (not checkpoint.sample_result and checkpoint.within_tolerance=='no'):
            return True
        if achievement(checkpoint.sales_snapshot,targets.get('day45_units_store_day'))['status'] in ('Amber','Red'):
            return True
        if writeoff_status(checkpoint.actual_writeoff_percent,targets.get('day45_writeoff_percent')) in ('Amber','Red'):
            return True
    return False


class CauseRow(forms.Form):
    cause=forms.CharField(label='Шалтгаан',widget=forms.Textarea(attrs={'rows':2}))
    evidence=forms.CharField(label='нотолгоо',widget=forms.Textarea(attrs={'rows':2}))


class LessonRow(forms.Form):
    kind=forms.ChoiceField(label='Төрөл',choices=[('','---------')]+LESSON_KINDS)
    what=forms.CharField(label='Юу',widget=forms.Textarea(attrs={'rows':2}))
    why=forms.CharField(label='Яагаад',widget=forms.Textarea(attrs={'rows':2}))
    tag=forms.ChoiceField(label='Түлхүүр үг',choices=[('','---------')]+LESSON_TAGS)


class ImprovementActionRow(forms.Form):
    what=forms.CharField(label='Юу',widget=forms.Textarea(attrs={'rows':2}))
    who=forms.CharField(label='Хэн',max_length=200)
    when=forms.DateField(label='Хэзээ',widget=forms.DateInput(format='%Y-%m-%d',attrs={'type':'date'}))

def derived_values(food,data):
    from .gate0 import initial_brief as gate0_data
    from .gate2 import initial_brief as gate2_data
    from .gate2_typed import derived_values as gate2_calcs, Gate2Form
    from .launch import achievement
    original=gate0_data(food) if food else {}
    launch=gate2_data(food) if food else {}
    targets=Gate2Form(initial=launch,food=food).initial if food else {}
    def decimal(value):
        try:
            value=Decimal(str(value))
            return value if value.is_finite() else None
        except (InvalidOperation,ValueError,TypeError): return None
    def date_value(value):
        try: return value if isinstance(value,date) else date.fromisoformat(str(value))
        except (ValueError,TypeError): return None
    planned=date_value(original.get('planned_launch_date'))
    actual=date_value(food.market_launch_date) if food else None
    late=max(0,(actual-planned).days) if planned and actual else None
    result={
        'planned_vs_actual_launch_date':str(planned) if planned else '',
        'actual_launch_date':str(actual) if actual else '',
        'launch_days_late':late,
        'launch_delay_reason':launch.get('launch_date_change_reason') or '',
    }
    total_margin=decimal(original.get('cu_total_margin'))
    writeoff=decimal(data.get('writeoff_percent_of_cost'))
    from .target_costing import after_writeoff_margin
    result['margin_after_writeoff']=after_writeoff_margin(total_margin,writeoff)
    has_promotion=launch.get('marketing_has_promotion')=='yes'
    promotion_cost=decimal(launch.get('marketing_budget')) if has_promotion else None
    promotion_profit=decimal(data.get('promotion_incremental_profit'))
    result['promotion_cost']=promotion_cost
    result['promotion_roi']=((promotion_profit/promotion_cost).quantize(Decimal('0.0001'))
                             if promotion_cost is not None and promotion_cost>0 and promotion_profit is not None else None)
    for actual_key,target_key,output in [
        ('sales_vs_target','day45_units_store_day','sales'),
        ('margin_after_writeoff','day45_margin_percent','margin'),
        ('writeoff_percent_of_cost','day45_writeoff_percent','writeoff'),
    ]:
        observed=decimal(result.get(actual_key) if actual_key in result else data.get(actual_key))
        target=decimal(targets.get(target_key))
        result[output+'_target']=target
        result[output+'_difference']=(observed-target).quantize(Decimal('0.01')) if observed is not None and target is not None else None
    sales=achievement(data.get('sales_vs_target'),result['sales_target'])
    result['sales_attainment_percent']=sales['percent']
    result['sales_status']=sales['status']
    from .cogs_widgets import status_label
    difference=result['sales_difference']
    attainment=result['sales_attainment_percent']
    result['sales_performance']='Зөрүү: %s · Биелэлт: %s · %s' % (
        format(difference,'.2f') if difference is not None else '—',
        format(attainment,'.2f')+'%' if attainment is not None else '—',
        status_label(sales['status']),
    )
    records=list(food.launch_checkpoints.all()) if food else []
    checkpoints={item.day:item.within_tolerance for item in records}
    result['shelf_samples_day7_day14']=checkpoints.get(7,'')
    result['day14_sample_within_tolerance']=checkpoints.get(14,'')
    sample_labels={'within':'Тэнцсэн','conditional':'Засвартай','outside':'Тэнцээгүй','yes':'Тэнцсэн','no':'Тэнцээгүй'}
    samples={item.day:sample_labels.get(item.sample_result or item.within_tolerance,'Бүртгэгдээгүй') for item in records}
    result['sample_results']='\n'.join('Day %s: %s' % (day,samples.get(day,'Бүртгэгдээгүй')) for day in (7,14,30))
    slots=set(food.activities.exclude(attachment='').values_list('attachment_slot',flat=True)) if food else set()
    if food:
        slots.update(food.gate2_files.exclude(file='').values_list('slot_code',flat=True))
    has_cogs=gate2_calcs(food,launch.get('typed_cogs'),launch.get('launch_date'))['final_cogs_invoice_price'] is not None if food else False
    flags={
        'handover_final_cogs':has_cogs or 'G2-F11' in slots,
        'handover_technology_document':bool(launch.get('final_technology_transfer_document')) or 'G2-F5' in slots,
        'handover_label':launch.get('label_checked')=='yes' or bool((launch.get('_legacy_free_text') or {}).get('label_check')) or 'G2-F7' in slots,
        'handover_marketing_plan':bool(launch.get('marketing_channels') or launch.get('marketing_plan')) or 'G2-F9' in slots,
    }
    result.update({key:'yes' if value else 'no' for key,value in flags.items()})
    result['handover_pack_complete']='yes' if all(flags.values()) else 'no'
    return result

class Gate3Form(forms.Form):
    timing_keys=('planned_vs_actual_launch_date','actual_launch_date','launch_days_late','launch_delay_reason')
    sales_keys=('sales_vs_target','sales_target','sales_performance','writeoff_percent_of_cost',
                'writeoff_target','margin_after_writeoff','margin_target','availability','actual_store_count')
    quality_keys=('sample_results','complaints','complaint_types','complaints_closed','customer_comments')
    promotion_keys=('promotion_cost','promotion_incremental_profit','promotion_roi')
    lesson_keys=('root_cause','root_cause_evidence','lesson_rows','cause_rows')
    handover_keys=('handover_final_cogs','handover_technology_document','handover_label','handover_marketing_plan','handover_pack_complete')
    decision_keys=('decision',)+handover_keys+('expansion_store_count','expansion_date','improvement_actions',
                   'discontinue_date','remaining_stock_plan','handover_package')
    decision_groups={'expand':('expansion_store_count','expansion_date'),
                     'improve':('improvement_actions',),
                     'remove':('discontinue_date','remaining_stock_plan'),
                     'handover':('handover_package',)}

    @property
    def timing_fields(self): return [self[key] for key in self.timing_keys]

    @property
    def sales_fields(self): return [self[key] for key in self.sales_keys]

    @property
    def quality_fields(self): return [self[key] for key in self.quality_keys]

    @property
    def launch_nps_summary(self):
        scores={row.day:row.nps_percent for row in self.food.launch_checkpoints.all()} if self.food else {}
        rows=[{'day':day,'source':'%s.10'%index,'score':scores.get(day)}
              for index,day in enumerate((7,14,30),1)]
        values=[row['score'] for row in rows if row['score'] is not None]
        return {'rows':rows,'count':len(values),
                'average':sum(values,Decimal(0))/len(values) if values else None}

    @property
    def promotion_fields(self): return [self[key] for key in self.promotion_keys] if self.has_promotion else []

    @property
    def lesson_fields(self): return [self[key] for key in self.lesson_keys]

    @property
    def decision_fields(self): return [self[key] for key in self.decision_keys]

    @property
    def remaining_fields(self): return [field for field in self if field.name not in self.timing_keys+self.sales_keys+self.quality_keys+self.promotion_keys+self.lesson_keys+self.decision_keys]

    def __init__(self,*args,food=None,submission=False,**kwargs):
        super().__init__(*args,**kwargs)
        self.food=food
        self.submission=submission
        decision=self.data.get('decision') if self.is_bound else self.initial.get('decision')
        self.selected_decision=decision
        from .gate2 import initial_brief as gate2_data
        launch=gate2_data(food) if food else {}
        self.has_promotion=launch.get('marketing_has_promotion')=='yes'
        def add(key,label,number,field):
            field.required=False
            field.label=label
            field.gate_number=number
            field.help_text=number+' · '+str(field.help_text or '')
            self.fields[key]=field
        def text(): return forms.CharField(widget=forms.Textarea(attrs={'rows':2}))
        def number(minimum=0,maximum=None): return forms.DecimalField(min_value=minimum,max_value=maximum,max_digits=14,decimal_places=2)
        def enum(items,disabled=False): return forms.ChoiceField(choices=[('','---------')]+items,disabled=disabled)
        def readonly(): return forms.CharField(disabled=True)
        yesno=[('yes','Тийм'),('no','Үгүй')]
        add('planned_vs_actual_launch_date','Төлөвлөсөн огноо (Gate 0 1.6-аас)','1.1',readonly())
        add('actual_launch_date','Нэвтрүүлсэн огноо (Launch GO Бодитоор нэвтрүүлсэн огноо-оос)','1.2',readonly())
        add('launch_days_late','Хоцорсон хоног','1.3',readonly())
        add('launch_delay_reason','Хоцорсон шалтгаан (Gate 2 5.4-өөс)','1.4',forms.CharField(disabled=True,widget=forms.Textarea(attrs={'rows':2})))
        add('sales_vs_target','45 хоногийн бодит APSD','2.1',number())
        add('sales_target','Зорилтот APSD (Gate 2 7.1-ээс)','2.2',readonly())
        add('sales_performance','APSD зөрүү, биелэлт % ба төлөв','2.3',forms.CharField(disabled=True,widget=forms.Textarea(attrs={'rows':2,'class':'gate3-sales-performance'})))
        self.fields['sales_performance'].help_text+=' Ногоон ≥100%, Шар ≥80% ба <100%, Улаан <80%. Зөрүү = бодит − зорилт.'
        add('writeoff_percent_of_cost','45 хоногийн бодит акт %','2.4',number(0,100))
        add('writeoff_target','Акт зорилт (Gate 2 7.2-оос)','2.5',readonly())
        add('margin_after_writeoff','Бодит актын дараах ашиг % (= Gate 0 3.9 − Gate 3 2.4)','2.6',readonly())
        self.fields['margin_after_writeoff'].help_text+=' Автоматаар тооцоолно: Gate 0 3.9 − Gate 3 2.4.'
        from .gate0 import initial_brief as gate0_data
        total_margin=gate0_data(food).get('cu_total_margin') if food else None
        self.fields['margin_after_writeoff'].widget.attrs['data-total-margin']=str(total_margin) if total_margin is not None else ''
        add('margin_target','Ашгийн зорилт (Gate 2 7.3-аас)','2.7',readonly())
        add('availability','Бараагүй байсан дэлгүүр-хоног (%)','2.8',forms.CharField(max_length=200))
        self.fields['availability'].help_text+=' Энэ нь бараа тасарсан дэлгүүр-хоногийн хувь юм.'
        add('actual_store_count','Хамрагдсан дэлгүүрийн бодит тоо','2.9',forms.IntegerField(min_value=0,max_value=2147483647))
        add('sample_results','Day 7, Day 14 ба Day 30 дээжийн үр дүн','3.1',forms.CharField(disabled=True,widget=forms.Textarea(attrs={'rows':3})))
        self.fields['sample_results'].help_text+=' Launch GO хяналтын цэгээс автоматаар авна.'
        add('complaints','Гомдлын тоо (нэвтрүүлснээс хойш 45 хоног)','3.2',forms.IntegerField(min_value=0))
        self.fields['complaints'].gate_required=True
        self.fields['complaints'].required=submission
        add('complaint_types','Гомдлын төрөл','3.3',forms.MultipleChoiceField(choices=COMPLAINT_TYPES,widget=forms.SelectMultiple))
        add('complaints_closed','Гомдлыг хаасан эсэх','3.4',enum(yesno))
        add('customer_comments','Хэрэглэгчийн гол санал','3.6',text())
        add('promotion_cost','Урамшууллын зардал (Gate 2 6.3-аас, ₮)','4.1',readonly())
        add('promotion_incremental_profit','Урамшууллын үеийн нэмэлт ашиг (₮)','4.2',number(None))
        self.fields['promotion_incremental_profit'].disabled=not self.has_promotion
        add('promotion_roi','ROI (4.2 ÷ 4.1)','4.3',readonly())
        self.fields['promotion_roi'].help_text+=' Нэмэлт ашиг ÷ урамшууллын зардал (харьцаа). Зардал 0 эсвэл хоосон бол тооцоолохгүй.'
        add('root_cause','Шалтгааны онош','5.1',enum(ROOT_CAUSES))
        add('root_cause_evidence','Шалтгааны нотолгоо','5.2',text())
        add('lesson_rows','Сургамж (мөр): төрөл · юу · яагаад · шошго','5.3',RowsField(LessonRow,minimum=1 if submission else 0,complete=submission))
        self.fields['lesson_rows'].gate_required=True
        add('cause_rows','Шалтгаан','5.4',RowsField(CauseRow,required=False,complete=submission))
        add('decision','Шийдвэр','6.1',enum(DECISIONS))
        self.fields['decision'].gate_required=True
        self.fields['decision'].required=submission
        add('expansion_store_count','Өргөжүүлэх бол: шинэ дэлгүүрийн тоо','6.7',forms.IntegerField(min_value=1,max_value=2147483647))
        add('expansion_date','Өргөжүүлэх огноо','6.8',forms.DateField(widget=forms.DateInput(format='%Y-%m-%d',attrs={'type':'date'})))
        add('improvement_actions','Сайжруулах бол: арга хэмжээ (мөр: юу · хэн · хэзээ)','6.9',RowsField(ImprovementActionRow,minimum=1 if submission and decision=='improve' else 0,complete=submission and decision=='improve'))
        add('discontinue_date','Хасах бол: зогсоох огноо','6.10',forms.DateField(widget=forms.DateInput(format='%Y-%m-%d',attrs={'type':'date'})))
        add('remaining_stock_plan','Үлдэгдэл түүхий эд ба савлагааны төлөвлөгөө','6.11',text())
        for key,label in [('handover_final_cogs','Эцсийн COGS байгаа эсэх'),('handover_technology_document','Технологи шилжүүлэх баримт байгаа эсэх'),('handover_label','Шошго байгаа эсэх'),('handover_marketing_plan','Маркетингийн төлөвлөгөө байгаа эсэх'),('handover_pack_complete','Handover багц бүрэн эсэх')]:
            add(key,label,'6.%s'%(self.handover_keys.index(key)+2),enum(yesno,True))
        add('handover_package','Шилжүүлэлтийн багц (журмын №13 маягт)','6.12',text())
        from .dropdown_options import apply_options
        apply_options(self, 'gate3')
        # This dropdown is restricted to the six specified complaint categories.
        self.fields['complaint_types'].choices=COMPLAINT_TYPES
        self.fields['complaint_types'].widget=forms.SelectMultiple(attrs={'data-multiselect':True,'data-fixed-choices':True},choices=COMPLAINT_TYPES)
        self.fields['root_cause'].choices=[('','---------')]+ROOT_CAUSES
        self.fields['root_cause'].widget=forms.Select(attrs={'data-fixed-choices':True},choices=self.fields['root_cause'].choices)
        self.fields['decision'].choices=[('','---------')]+DECISIONS
        self.fields['decision'].widget=forms.Select(attrs={'data-fixed-choices':True},choices=self.fields['decision'].choices)
        for group,keys in self.decision_groups.items():
            active=decision in ('expand','continue','improve') if group=='handover' else decision==group
            for key in keys:
                field=self.fields[key]
                field.frontend_hidden=not active
                field.gate_decision_conditional=True
                field.gate_required=active
                field.required=submission and active and key!='improvement_actions'
        raw_count=self.data.get('complaints') if self.is_bound else self.initial.get('complaints')
        try: has_complaints=int(raw_count)>0
        except (ValueError,TypeError): has_complaints=False
        for key in ('complaint_types','complaints_closed'):
            field=self.fields[key]
            field.gate_complaint_conditional=True
            field.gate_required=has_complaints
            field.required=submission and has_complaints
        self.legacy_values=[]
        if self.initial.get('complaint_type'):
            self.legacy_values.append(('Өмнөх гомдлын төрөл',self.initial['complaint_type']))
        if not self.is_bound:
            for key,field in self.fields.items():
                value=self.initial.get(key)
                if value in (None,'',[]): continue
                try: field.clean(value)
                except (forms.ValidationError,ValueError,TypeError):
                    self.legacy_values.append((field.label,value))
                    self.initial[key]=[] if isinstance(field,forms.MultipleChoiceField) else ''
        self.initial.update(derived_values(food,self.data if self.is_bound else self.initial))
        self.fields['sales_performance'].widget.attrs['data-cogs-status']=self.initial['sales_status']
        self.has_prior_status_issue=prior_status_issue(food)
        self.has_diagnosis_issue=self.has_prior_status_issue or self.initial['sales_status'] in ('Amber','Red')
        cause=self.data.get('root_cause') if self.is_bound else self.initial.get('root_cause')
        evidence_needed=bool(self.has_diagnosis_issue and cause)
        self.fields['root_cause'].frontend_hidden=not self.has_diagnosis_issue
        self.fields['root_cause_evidence'].frontend_hidden=not evidence_needed
        self.fields['root_cause_evidence'].gate_cause_evidence_conditional=True
        self.fields['root_cause_evidence'].gate_required=evidence_needed
        self.fields['root_cause_evidence'].required=submission and evidence_needed

    def clean(self):
        data=super().clean()
        if 'complaint_types' in data:
            data['complaint_types']=list(dict.fromkeys(data['complaint_types']))
        data.update(derived_values(self.food,data))
        if not (self.has_prior_status_issue or data['sales_status'] in ('Amber','Red')):
            data['root_cause']=self.initial.get('root_cause') or ''
            data['root_cause_evidence']=self.initial.get('root_cause_evidence') or ''
        decision=data.get('decision')
        for group,keys in self.decision_groups.items():
            active=decision in ('expand','continue','improve') if group=='handover' else decision==group
            if not active:
                for key in keys:
                    data[key]=self.initial.get(key,[] if key=='improvement_actions' else None)
        if self.submission and decision in ('expand','continue','improve'):
            if not self.food or not self.food.gate3_files.filter(slot_code='G3-F4').exclude(file='').exists():
                self.add_error(None,'6.13 Шилжүүлэлтийн багцын файл (журмын №13 маягт) заавал хавсаргана уу.')
        return data

    @property
    def delay_reason_recommended(self):
        values=getattr(self,'cleaned_data',{})
        return (values.get('launch_days_late') or 0)>7 and not values.get('launch_delay_reason')

