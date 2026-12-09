"""Gate 3 review fields; types and business rules will be defined later."""
from django.db import transaction

FIELDS = [
    ('1.1','planned_vs_actual_launch_date','Төлөвлөсөн огноо (Gate 0 1.6-аас)'),
    ('1.2','actual_launch_date','Нэвтрүүлсэн огноо (Launch GO Бодитоор нэвтрүүлсэн огноо-оос)'),
    ('1.3','launch_days_late','Хоцорсон хоног'),
    ('1.4','launch_delay_reason','Хоцорсон шалтгаан (Gate 2 5.4-өөс)'),
    ('2.1','sales_vs_target','45 хоногийн бодит APSD'),
    ('2.2','sales_target','Зорилтот APSD (Gate 2 7.1-ээс)'),
    ('2.3','sales_performance','APSD зөрүү, биелэлт % ба төлөв'),
    ('2.4','writeoff_percent_of_cost','45 хоногийн бодит акт %'),
    ('2.5','writeoff_target','Акт зорилт (Gate 2 7.2-оос)'),
    ('2.6','margin_after_writeoff','Бодит актын дараах ашиг %'),
    ('2.7','margin_target','Ашгийн зорилт (Gate 2 7.3-аас)'),
    ('2.8','availability','Бараагүй байсан дэлгүүр-хоног (%)'),
    ('2.9','actual_store_count','Хамрагдсан дэлгүүрийн бодит тоо'),
    ('3.1','sample_results','Day 7, Day 14 ба Day 30 дээжийн үр дүн'),
    ('3.2','complaints','Гомдлын тоо (нэвтрүүлснээс хойш 45 хоног)'),
    ('3.3','complaint_types','Гомдлын төрөл'),
    ('3.4','complaints_closed','Гомдлыг хаасан эсэх'),
    ('3.6','customer_comments','Хэрэглэгчийн гол санал'),
    ('4.1','promotion_cost','Урамшууллын зардал (Gate 2 6.3-аас, ₮)'),
    ('4.2','promotion_incremental_profit','Урамшууллын үеийн нэмэлт ашиг (₮)'),
    ('4.3','promotion_roi','ROI (4.2 ÷ 4.1)'),
    ('5.1','root_cause','Шалтгааны онош'),
    ('5.2','root_cause_evidence','Шалтгааны нотолгоо'),
    ('5.3','lesson_rows','Сургамж (мөр): төрөл · юу · яагаад · шошго'),
    ('5.4','cause_rows','Шалтгаан'),
    ('6.1','decision','Шийдвэр'),
    ('6.2','handover_final_cogs','Эцсийн COGS байгаа эсэх'),
    ('6.3','handover_technology_document','Технологи шилжүүлэх баримт байгаа эсэх'),
    ('6.4','handover_label','Шошго байгаа эсэх'),
    ('6.5','handover_marketing_plan','Маркетингийн төлөвлөгөө байгаа эсэх'),
    ('6.6','handover_pack_complete','Handover багц бүрэн'),
    ('6.7','expansion_store_count','Шинэ дэлгүүрийн тоо'),
    ('6.8','expansion_date','Өргөжүүлэх огноо'),
    ('6.9','improvement_actions','Сайжруулах бол: арга хэмжээ'),
    ('6.10','discontinue_date','Зогсоох огноо'),
    ('6.11','remaining_stock_plan','Үлдэгдэл түүхий эд ба савлагааны төлөвлөгөө'),
    ('6.12','handover_package','Шилжүүлэлтийн багц (журмын №13 маягт)'),
]

FILE_SLOTS = [
    ('G3-F3','Гомдлын бүртгэл'),
    ('G3-F4','Шилжүүлэлтийн багцын файл (журмын №13 маягт)'),
]

def file_slots(food):
    files=list(food.gate3_files.select_related('uploader'))
    return [{'key':key,'label':label,'number':'3.5' if key=='G3-F3' else '6.13','inline':True,
             'required':key=='G3-F4','files':[item for item in files if item.slot_code==key]} for key,label in FILE_SLOTS]

@transaction.atomic
def save_slot_file(food,user,key,uploaded):
    from .models import Activity,Gate3File
    label=dict(FILE_SLOTS)[key]
    activity=Activity.objects.create(food=food,actor=user,text='%s · %s' % (key,label))
    return Gate3File.objects.create(development=food,slot_code=key,file=uploaded,
        original_filename=uploaded.name[:255],uploader=user,uploaded_at=activity.created,activity=activity)

from .gate3_typed import Gate3Form

def initial_brief(food):
    from .gate_storage import read_gate, serialize
    data=read_gate(3,food)
    from .gate3_typed import derived_values
    data.update({key:serialize(value) for key,value in derived_values(food,data).items()})
    return data


def save_brief(food,data):
    from .gate_storage import save_gate
    from .gate3_typed import derived_values
    payload=dict(data)
    payload.update(derived_values(food,payload))
    for key in ('sales_performance','sales_status','sample_results'):
        payload.pop(key,None)
    # Retired controls stay in storage for historical reference.
    from .models import Gate3
    record=Gate3.objects.filter(development=food).first()
    if record:
        for key in ('customer_feedback','complaint_type','lesson_card','lesson_stop','lesson_change'):
            payload.setdefault(key,getattr(record,key))
        payload.setdefault('lesson_tags',list(record.lesson_tags.values_list('value',flat=True)))
    return save_gate(3,food,payload)
