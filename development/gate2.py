"""Gate 2 inputs; data types and business rules will be defined later."""
from django.db import transaction

FIELDS = [
    ('1.1','mass_trial_result','Үйлдвэрлэлийн туршилтын хэмжээ (ширхэг)'),
    ('2.2','recipe_change_reason','Жор өөрчилсөн шалтгаан'),
    ('2.4','final_cogs_invoice_price','Эцсийн COGS'),
    ('2.5','cogs_limit','Gate 0 COGS хязгаар'),
    ('2.6','cogs_gap_percent','COGS зөрүү (%)'),
    ('2.6','cogs_status','COGS төлөв'),
    ('2.7','vendor_invoice_price','Нийлүүлэгчийн нэхэмжлэхийн үнэ (₮, НӨАТ-гүй)'),
    ('2.8','front_margin_percent','Бодит үнээрх CU ашгийн хувь (%)'),
    ('2.9','margin_gap_points','CU ашгийн зорилтоос дутсан зөрүү (нэгж хувь)'),
    ('2.10','implied_vendor_margin_percent','Бодит үнээрх нийлүүлэгчийн ашгийн хувь (%)'),
    ('2.11','invoice_price_status','Нийлүүлэх үнийн үнэлгээ'),
    ('2.12','overall_cost_status','Өртгийн нэгдсэн үнэлгээ'),
    ('3.1','lab_results_approved_shelf_life','Микробиологийн шинжилгээ (Тэнцсэн / Тэнцээгүй)'),
    ('3.2','chemical_lab_result','Химийн шинжилгээ'),
    ('3.3','approved_shelf_life_hours','Батлагдсан хадгалах хугацаа (цаг)'),
    ('1.9','technology_transfer_date','Баримтын огноо'),
    ('4.1','label_allergens','Орцын жагсаалтад мэдэгдсэн харшил үүсгэгчид (MNS 6648:2016)'),
    ('4.2','nutrition_info','Шим тэжээлийн мэдээлэл (100 г тутамд)'),
    ('4.3','label_checked','Шошгыг шалгасан эсэх'),
    ('5.8','barcode_system_registration','Баркод'),
    ('5.5','allocation','Дэлгүүрийн тоо'),
    ('5.6','launch_target_apsd','Зорилтот APSD'),
    ('5.7','first_order_units','Эхний захиалгын таамаг (ширхэг)'),
    ('5.9','sku_code_requested','SKU код хүссэн эсэх'),
    ('5.10','pos_name_price_checked','POS нэр, үнийг шалгасан эсэх'),
    ('5.11','supply_readiness','Эхний 2 долоо хоногийн түүхий эд, савлагаа бэлэн эсэх'),
    ('5.12','cold_chain_temperature','Хадгалах температур'),
    ('6.1','marketing_has_promotion','Урамшуулал байгаа эсэх (тийм / үгүй)'),
    ('6.2','marketing_promotion','Урамшууллын төрөл'),
    ('6.3','marketing_budget','Урамшууллын төсөв (₮)'),
    ('6.4','marketing_start_date','Маркетинг эхлэх огноо'),
    ('6.5','marketing_end_date','Маркетинг дуусах огноо'),
    ('6.6','marketing_channels','Маркетингийн сувгууд'),
    ('1.5','quality_tolerance_baseline','Бүтээгдэхүүний цэвэр жин (г)'),
    ('7.1','day45_units_store_day','Зорилтот APSD'),
    ('7.2','day45_writeoff_percent','45 хоногийн акт %'),
    ('7.3','day45_margin_percent','45 хоногийн актын дараах ашиг %'),
    ('7.4','day45_change_reason','Зорилт өөрчилсөн шалтгаан'),
    ('5.1','launch_date','Төлөвлөсөн нэвтрүүлэх огноо'),
    ('5.2','original_launch_date','Gate 0 төлөвлөсөн огноо'),
    ('5.3','launch_delay_days','Төлөвлөгөөнөөс зөрсөн хоног'),
    ('5.4','launch_date_change_reason','Огноо өөрчилсөн шалтгаан'),
]

FILE_SLOTS = [
    ('G2-F1','Масс туршилтын бүртгэл (файл)'),
    ('G2-F2','Нийлүүлэгчийн эцсийн үнийн санал (файл)'),
    ('G2-F3','Лабораторийн тайлан (файл)'),
    ('G2-F4','Хадгалах хугацааны тайлан (файл)'),
    ('G2-F5','Технологи шилжүүлэх баримт, гарын үсэгтэй (файл)'),
    ('G2-F6','HACCP / CCP төлөвлөгөө (файл)'),
    ('G2-F7','Шошгоны эцсийн загвар (файл)'),
    ('G2-F8','Савлагааны эцсийн техникийн тодорхойлолт (файл)'),
    ('G2-F9','Маркетингийн төлөвлөгөө (файл)'),
    ('G2-F12','ISF Manual'),
    ('G2-F13','Чанарын стандарт (файл)'),
]

def available_file_slots(food):
    from .gate0 import initial_brief as gate0_brief
    isf=gate0_brief(food).get('category')=='ISF'
    return [(key,label) for key,label in FILE_SLOTS if key!='G2-F12' or isf]


def file_slots(food):
    files=list(food.gate2_files.select_related('uploader'))
    inline_files=list(food.activities.filter(attachment_stage='gate2',attachment_slot__in=['G2-F12','G2-F13']).select_related('actor').order_by('-created','-pk'))
    inline_numbers={'G2-F5':'1.10','G2-F1':'1.11','G2-F13':'1.12','G2-F2':'2.13','G2-F12':'2.12','G2-F3':'3.4','G2-F4':'3.5','G2-F6':'3.6','G2-F7':'4.4','G2-F8':'4.5','G2-F9':'6.7'}
    return [{'key':key,'label':label,'number':inline_numbers.get(key,key),'inline':key in inline_numbers,'required':key in ('G2-F5','G2-F2','G2-F3','G2-F6','G2-F7','G2-F8'),'files':[item for item in inline_files if item.attachment_slot==key] if key in ('G2-F12','G2-F13') else [item for item in files if item.slot_code==key]} for key,label in available_file_slots(food)]

@transaction.atomic
def save_slot_file(food,user,key,uploaded):
    from .models import Activity, Gate2, Gate2File
    label=dict(available_file_slots(food))[key]
    if key in ('G2-F12','G2-F13'):
        activity=Activity.objects.create(food=food,actor=user,text='%s · %s' % (key,label),attachment=uploaded,attachment_name=uploaded.name[:255],attachment_stage='gate2',attachment_slot=key)
        if key == 'G2-F13':
            Gate2.objects.update_or_create(development_id=food.pk, defaults={
                'quality_standard_file': activity.attachment.name,
                'quality_standard_filename': activity.attachment_name,
                'quality_standard_uploaded_by_id': activity.actor_id,
                'quality_standard_uploaded_at': activity.created,
            })
        return activity
    activity=Activity.objects.create(food=food,actor=user,text='%s · %s' % (key,label))
    return Gate2File.objects.create(development=food,slot_code=key,file=uploaded,
        original_filename=uploaded.name[:255],uploader=user,uploaded_at=activity.created,activity=activity)

from .gate2_typed import Gate2Form

def initial_brief(food):
    from .gate_storage import read_gate, serialize
    data=read_gate(2,food)
    if data.get('approved_shelf_life_hours') is None and isinstance(data.get('approved_shelf_life_days'),int):
        data['approved_shelf_life_hours']=data['approved_shelf_life_days']*24
    from .gate2_typed import derived_values
    data.update({key:serialize(value) for key,value in derived_values(food,None,data.get('launch_date'),data.get('vendor_invoice_price')).items()})
    return data


def save_brief(food,data):
    from .gate_storage import save_gate
    payload=dict(data)
    from .models import Gate2
    for key in ('marketing_plan','final_technology_transfer_document'):
        if key not in payload:
            payload[key]=Gate2.objects.filter(development_id=food.pk).values_list(key,flat=True).first()
    if food.recipe_version is not None: payload['final_recipe_version']=food.recipe_version
    return save_gate(2,food,payload)
