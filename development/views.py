import csv
from contextlib import nullcontext
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Q, Count
from django.http import HttpResponse, HttpResponseForbidden, FileResponse, Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods
from django.utils import timezone
from .models import Food, Supplier, Ingredient, RecipeLine, Activity, Gate0File, Gate1File, Gate2File, Gate3File, STAGES
from .workflow import context as gate_context, transition, GateAccessQuery, invalidate_approvals, submission_form
from .forms import SupplierForm, IngredientForm, Gate1LineForm, Gate1PackagingForm
from .gate0 import Gate0Form, initial_brief, save_brief, FILE_SLOTS, file_slots, save_slot_file
from .gate1 import Gate1Form, initial_brief as initial_gate1, save_brief as save_gate1, FILE_SLOTS as GATE1_FILE_SLOTS, file_slots as gate1_file_slots, save_slot_file as save_gate1_file
from .gate2 import Gate2Form, initial_brief as initial_gate2, save_brief as save_gate2, FILE_SLOTS as GATE2_FILE_SLOTS, file_slots as gate2_file_slots, save_slot_file as save_gate2_file, available_file_slots as available_gate2_file_slots
from .gate3 import Gate3Form, initial_brief as initial_gate3, save_brief as save_gate3, FILE_SLOTS as GATE3_FILE_SLOTS, file_slots as gate3_file_slots, save_slot_file as save_gate3_file
from .gate3_typed import ROOT_CAUSES,LESSON_TAGS,LESSON_KINDS
from .timing import record_transition,gate_timing
from .pictures import ProcessPictureForm
from .models import ProcessPicture
from .db import write_transaction
from .launch import checkpoint_cards,can_edit_checkpoint,checkpoint_slots,CheckpointForm,save_checkpoint,LaunchDecisionForm,save_launch_decision,LaunchDateForm

@login_required
def lessons(request):
    from .models import Gate3
    from .gate_storage import read_record
    records=[]
    for brief in Gate3.objects.select_related('development').order_by('-development__updated'):
        data=read_record(3,brief)
        lesson=(data.get('lesson_card') or '').strip()
        stop=(data.get('lesson_stop') or '').strip()
        change=(data.get('lesson_change') or '').strip()
        rows=[{'kind':dict(LESSON_KINDS).get(row.get('kind'),row.get('kind')),
               'what':row.get('what',''),'why':row.get('why',''),
               'tag':dict(LESSON_TAGS).get(row.get('tag'),row.get('tag'))} for row in data.get('lesson_rows',[])]
        if rows or lesson or stop or change:
            cause=data.get('root_cause','')
            records.append({'food':brief.development,'rows':rows,'lesson':lesson,'stop':stop,'change':change,'root_cause':dict(ROOT_CAUSES).get(cause,cause),'evidence':data.get('root_cause_evidence',''),'tags':[dict(LESSON_TAGS).get(tag,tag) for tag in data.get('lesson_tags',[])]})
    return render(request,'lessons.html',{'lessons':records})

@login_required
def recipes(request):
    foods=Food.objects.filter(stage__in=['launch','gate3']).prefetch_related('lines__ingredient__supplier').order_by('name','pk')
    query=request.GET.get('q','').strip()
    if query: foods=foods.filter(Q(name__icontains=query)|Q(category__icontains=query))
    return render(request,'recipes.html',{'foods':foods,'query':query})

@login_required
def dashboard(request):
    today = timezone.localdate()
    month_start = today.replace(day=1)
    next_month = month_start.replace(year=today.year+1,month=1) if today.month == 12 else month_start.replace(month=today.month+1)
    foods = Food.objects.select_related('owner').prefetch_related('lines__ingredient').order_by('-updated')
    query = request.GET.get('q','')
    if query: foods = foods.filter(Q(name__icontains=query)|Q(category__icontains=query))
    counts = dict(foods.order_by().values('stage').annotate(count=Count('pk')).values_list('stage','count'))
    stage_summary = [{'key':key,'label':label,'count':counts.get(key,0)} for key,label in STAGES]
    stage = request.GET.get('stage','')
    if stage: foods = foods.filter(stage=stage)
    return render(request,'dashboard.html',{'foods':foods,'stages':STAGES,'total':Food.objects.count(),'review':Food.objects.exclude(review_status='draft').count(),'ready':Food.objects.filter(stage='launch').count(),'suppliers_count':Supplier.objects.count(),'production_this_month':Food.objects.filter(production_date__gte=month_start,production_date__lt=next_month).count(),'market_launches_this_year':Food.objects.filter(market_launch_date__gte=today.replace(month=1,day=1),market_launch_date__lte=today).count(),'sla_due':Food.objects.filter(due__lte=today).filter(completed=False).count(),'stage_summary':stage_summary,'stats_today':today})

@login_required
@require_http_methods(['GET','POST'])
def create_food(request):
    if not (request.user.is_superuser or GateAccessQuery(request.user,'gate0','can_submit')): return HttpResponseForbidden('Бүтээгдэхүүний багийн эрх шаардлагатай')
    form = Gate0Form(request.POST if request.method == 'POST' else None,request.FILES if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            food = Food.objects.create(name='Нэргүй бүтээгдэхүүн',owner=request.user)
            save_brief(food,form.cleaned_data,user=request.user)
            from .gate_storage import ensure_gate_rows
            ensure_gate_rows(food)
            for key,_ in FILE_SLOTS:
                uploaded=request.FILES.get(key)
                if uploaded and uploaded.size: save_slot_file(food,request.user,key,uploaded)
            activity=Activity.objects.create(food=food,actor=request.user,text='Хөгжүүлэлтийн танилцуулга үүсгэв')
            record_transition(food,request.user,'created','','',activity)
            if form.launch_warning: messages.warning(request,'Нэвтрүүлэх огноо 30 хоногийн дотор байна. Энэ нь зөвхөн анхааруулга юм.')
        return redirect('detail',pk=food.pk)
    return render(request,'form.html',{'form':form,'gate0':True,'gate0slots':file_slots(),'title':'Gate 0 · Санаа ба танилцуулга','subtitle':'Бүтээгдэхүүний анхны мэдээллийг оруулна уу.'})

@login_required
@require_http_methods(['GET','POST'])
def detail(request,pk):
    with write_transaction() if request.method=='POST' else nullcontext():
        foods=Food.objects.prefetch_related('activities__gate0_file','activities__gate1_file','activities__gate2_file','activities__gate3_file','activities__actor')
        if request.method=='POST': foods=foods.select_for_update()
        food = get_object_or_404(foods,pk=pk)
        view_stage=request.GET.get('gate',food.stage)
        if view_stage not in dict(STAGES): raise Http404
        viewing_current=view_stage == food.stage
        if request.method == 'POST' and not viewing_current:
            return HttpResponseForbidden('Өөр үе шатны мэдээллийг зөвхөн харах боломжтой.')
        rights = gate_context(request.user,food)
        if not viewing_current:
            rights={key:False for key in rights}
        editable = rights['editable']
        picture_form = ProcessPictureForm()
        ingredient_form = Gate1LineForm(stage=view_stage)
        packaging_form = Gate1PackagingForm(instance=food)
        gate0form = Gate0Form(initial=initial_brief(food),food=food)
        gate1form = Gate1Form(initial=initial_gate1(food),food=food)
        gate2form = Gate2Form(initial=initial_gate2(food),food=food)
        gate3form = Gate3Form(initial=initial_gate3(food),food=food)
        launch_decision_form=LaunchDecisionForm(food=food)
        launch_date_form=LaunchDateForm(food=food)
        for field in launch_date_form.fields.values(): field.disabled=not editable
        for field in launch_decision_form.fields.values(): field.disabled=not editable
        for field in gate3form.fields.values(): field.disabled = field.disabled or not editable
        for field in gate2form.fields.values(): field.disabled = field.disabled or not editable
        for field in gate1form.fields.values(): field.disabled = field.disabled or not editable
        for field in gate0form.fields.values(): field.disabled = field.disabled or not editable
        submit_errors=[]
        def render_page(checkpoint_error=None):
            cards=checkpoint_cards(request.user,food)
            if not viewing_current:
                for card in cards:
                    card['editable']=False
                    for field in card['form'].fields.values(): field.disabled=True
            if checkpoint_error:
                for card in cards:
                    if card['day']==checkpoint_error['day']:
                        card['form']=checkpoint_error['form']
                        for upload in card['upload_fields']:
                            upload['field']=card['form'][upload['field'].name]
            return render(request,'detail.html',{'food':food,'timing':gate_timing(food),'pictures':food.pictures.all(),'picture_form':picture_form,'view_stage':view_stage,'view_stage_label':dict(STAGES)[view_stage],'viewing_current':viewing_current,'gate0form':gate0form,'gate1form':gate1form,'gate2form':gate2form,'gate3form':gate3form,'checkpoint_cards':cards,'launch_decision_form':launch_decision_form,'launch_date_form':launch_date_form,'gate3slots':gate3_file_slots(food),'gate2slots':gate2_file_slots(food),'gate1slots':gate1_file_slots(food),'gate0slots':file_slots(food),'stages':STAGES,'ingredient_form':ingredient_form,'packaging_form':packaging_form,'ingredient_unit_cost':food.unit_cost,'submit_errors':submit_errors,**rights})
        if request.method == 'POST':
            action = request.POST.get('action')
            if action == 'picture_upload':
                if not editable: return HttpResponseForbidden('Энэ үе шатыг засах эрх шаардлагатай.')
                picture_form = ProcessPictureForm(request.POST, request.FILES)
                if not picture_form.is_valid(): return render_page()
                picture = ProcessPicture.objects.create(
                    food=food, uploader=request.user,
                    original_filename=picture_form.cleaned_data['picture'].name[:255],
                    image=picture_form.image_content, thumbnail=picture_form.thumbnail_content,
                )
                Activity.objects.create(food=food,actor=request.user,text='Зураг нэмэв: '+picture.original_filename)
            elif action == 'picture_remove':
                if not editable: return HttpResponseForbidden('Энэ үе шатыг засах эрх шаардлагатай.')
                picture = get_object_or_404(ProcessPicture,pk=request.POST.get('picture_id'),food=food)
                Activity.objects.create(food=food,actor=request.user,text='Зураг хасав: '+picture.original_filename)
                picture.delete()
                transaction.on_commit(lambda: picture.image.delete(save=False))
                transaction.on_commit(lambda: picture.thumbnail.delete(save=False))
            elif action == 'slot_upload':
                if food.stage not in ['gate0','gate1','gate2','gate3'] or not editable: return HttpResponseForbidden('Энэ үе шатыг засах эрх шаардлагатай.')
                slots,save_file = {'gate0':(FILE_SLOTS,save_slot_file),'gate1':(GATE1_FILE_SLOTS,save_gate1_file),'gate2':(GATE2_FILE_SLOTS,save_gate2_file),'gate3':(GATE3_FILE_SLOTS,save_gate3_file)}[food.stage]
                if food.stage=='gate2': slots=available_gate2_file_slots(food)
                key=request.POST.get('slot','')
                if key not in dict(slots): return HttpResponseForbidden('Файлын талбар тохирохгүй байна.')
                uploaded=request.FILES.get('slot_file')
                if uploaded and uploaded.size:
                    save_file(food,request.user,key,uploaded)
                else:
                    messages.error(request,'Хавсаргах файлаа сонгоно уу.')
            elif action in ['launch_dates','add','remove','save','gate1_cost_save','launch_checkpoint_save']:
                return HttpResponseForbidden('This legacy form is no longer part of the gate process.')
            elif action == 'comment':
                comment = request.POST.get('comment','').strip()
                if comment: Activity.objects.create(food=food,actor=request.user,text=comment[:2000])
            elif action in ['submit','qa_accept','approve','return','escalate']:
                error = transition(request.user,food,action,request.POST.get('note','').strip()[:1000],role=request.POST.get('approval_role'))
                checked = submission_form(food) if error and action=='submit' else None
                if checked is not None and not checked.is_valid():
                    # Show each missing value under its own field instead of one long notice.
                    for name,field in checked.fields.items():
                        field.disabled = field.disabled or not editable
                        if name in checked.errors and getattr(field,'frontend_hidden',False):
                            submit_errors.extend('%s: %s' % (field.label,item) for item in checked.errors[name])
                    submit_errors.extend(checked.non_field_errors())
                    submit_errors.extend('%s: %s' % (key,item) for key,errors in checked.errors.items() if key!='__all__' and key not in checked.fields for item in errors)
                    if checked.errors: submit_errors.insert(0,'Заавал бөглөх талбаруудыг бөглөнө үү.')
                    if food.stage=='gate0': gate0form=checked
                    elif food.stage=='gate1': gate1form=checked
                    elif food.stage=='gate2': gate2form=checked
                    else: gate3form=checked
                    return render_page()
                if error: messages.error(request,error)
            elif action == 'checkpoint_save':
                try: day=int(request.POST.get('day',''))
                except (ValueError,TypeError): return HttpResponseForbidden('Хяналтын өдөр тохирохгүй байна.')
                if not can_edit_checkpoint(request.user,food,day): return HttpResponseForbidden('Энэ хяналтыг засах эрхгүй байна.')
                form=CheckpointForm(request.POST,request.FILES,day=day,food=food,user=request.user)
                if not form.is_valid():
                    checkpoint_error={'day':day,'form':form}
                    return render_page(checkpoint_error)
                save_checkpoint(food,request.user,form)
                for slot,key,label in checkpoint_slots(day):
                    uploaded=form.cleaned_data.get(key)
                    if uploaded:
                        Activity.objects.create(food=food,actor=request.user,
                            text='Launch GO / Day %s / %s' % (day,label),
                            attachment=uploaded,attachment_name=uploaded.name[:255],
                            attachment_stage='launch',attachment_slot=slot)
            elif action == 'launch_date_save':
                if food.stage!='launch' or not editable: return HttpResponseForbidden('Launch GO огноог засах эрхгүй байна.')
                launch_date_form=LaunchDateForm(request.POST,food=food)
                if not launch_date_form.is_valid(): return render_page()
                food.market_launch_date=launch_date_form.cleaned_data['market_launch_date']
                food.save(update_fields=['market_launch_date','updated'])
                Activity.objects.create(food=food,actor=request.user,text='Launch GO / Бодитоор нэвтрүүлсэн огноо: '+(food.market_launch_date.isoformat() if food.market_launch_date else '—'))
            elif action == 'launch_decision_save':
                if food.stage!='launch' or not editable: return HttpResponseForbidden('Launch GO шийдвэрийг засах эрхгүй байна.')
                launch_decision_form=LaunchDecisionForm(request.POST,food=food)
                if not launch_decision_form.is_valid(): return render_page()
                save_launch_decision(food,request.user,launch_decision_form)
            elif not editable: return HttpResponseForbidden('Хөгжүүлэлт түгжигдсэн эсвэл өөр баг хариуцаж байна')
            elif action in ['gate1_packaging_save','gate2_packaging_save']:
                if food.stage not in ['gate1','gate2'] or action != food.stage+'_packaging_save':
                    return HttpResponseForbidden('Савлагааны зардлыг зөвхөн тухайн Gate 1 эсвэл Gate 2-д засварлана.')
                packaging_form=Gate1PackagingForm(request.POST,instance=food)
                if not packaging_form.is_valid(): return render_page()
                packaging_form.save()
                food.recipe_version=(food.recipe_version or 0)+1
                food.save(update_fields=['recipe_version','updated'])
                Activity.objects.create(food=food,actor=request.user,text=food.get_stage_display().split(' · ')[0]+' / Packaging cost updated')
            elif action in ['gate1_line_add','gate1_line_update','gate1_line_remove','gate2_line_add','gate2_line_update','gate2_line_remove']:
                if food.stage not in ['gate1','gate2'] or not action.startswith(food.stage+'_line_'):
                    return HttpResponseForbidden('Тооцооллыг зөвхөн тухайн Gate 1 эсвэл Gate 2-д засварлана.')
                stage_label=food.get_stage_display().split(' · ')[0]
                if action.endswith('_line_remove'):
                    line=get_object_or_404(RecipeLine,pk=request.POST.get('line'),food=food)
                    description=stage_label+' · Орц хасав: '+line.ingredient.name
                    line.delete()
                else:
                    line=get_object_or_404(RecipeLine,pk=request.POST.get('line'),food=food) if action.endswith('_line_update') else None
                    ingredient_form=Gate1LineForm(request.POST,instance=line,stage=food.stage)
                    if not ingredient_form.is_valid(): return render_page()
                    line=ingredient_form.save(commit=False)
                    line.food=food
                    line.save()
                    description=stage_label+' · Орцын тооцоо хадгалав: %s · %s %s × ₮%s' % (line.ingredient.name,line.quantity,line.ingredient.unit,line.unit_price)
                food.recipe_version=(food.recipe_version or 0)+1
                food.save(update_fields=['updated','recipe_version'])
                Activity.objects.create(food=food,actor=request.user,text=description)
            elif action == 'gate3_save':
                if food.stage != 'gate3': return HttpResponseForbidden('Зөвхөн Gate 3-д засварлана.')
                gate3form = Gate3Form(request.POST,initial=initial_gate3(food),food=food)
                if gate3form.is_valid():
                    save_gate3(food,gate3form.cleaned_data)
                    Activity.objects.create(food=food,actor=request.user,text='Gate 3 мэдээллийг шинэчлэв')
                    if gate3form.delay_reason_recommended:
                        messages.warning(request,'Нэвтрүүлэлт 7-оос олон хоногоор хоцорсон байна. Gate 2 5.4-ийн хоцорсон шалтгаан бүртгэгдээгүй байна. Энэ нь хадгалахыг хориглохгүй.')
                else: return render_page()
            elif action == 'gate2_save':
                if food.stage != 'gate2': return HttpResponseForbidden('Зөвхөн Gate 2-д засварлана.')
                gate2form = Gate2Form(request.POST,initial=initial_gate2(food),food=food)
                if gate2form.is_valid():
                    save_gate2(food,gate2form.cleaned_data)
                    Activity.objects.create(food=food,actor=request.user,text='Gate 2 мэдээллийг шинэчлэв')
                else: return render_page()
            elif action == 'gate1_save':
                if food.stage != 'gate1': return HttpResponseForbidden('Зөвхөн Gate 1-д засварлана.')
                gate1form = Gate1Form(request.POST,request.FILES,initial=initial_gate1(food),food=food)
                if gate1form.is_valid():
                    save_gate1(food,gate1form.cleaned_data,user=request.user)
                    Activity.objects.create(food=food,actor=request.user,text='Gate 1 мэдээллийг шинэчлэв')
                else: return render_page()
            elif action == 'gate0_save':
                if food.stage != 'gate0': return HttpResponseForbidden('Зөвхөн Gate 0-д засварлана.')
                gate0form = Gate0Form(request.POST,request.FILES,initial=initial_brief(food),food=food)
                if gate0form.is_valid():
                    save_brief(food,gate0form.cleaned_data,user=request.user)
                    Activity.objects.create(food=food,actor=request.user,text='Gate 0 танилцуулгын мэдээллийг шинэчлэв')
                    if gate0form.launch_warning: messages.warning(request,'Нэвтрүүлэх огноо 30 хоногийн дотор байна. Энэ нь зөвхөн анхааруулга юм.')
                else: return render_page()
            if action not in ['comment','submit','qa_accept','approve','return','escalate']:
                invalidate_approvals(food)
            return redirect('detail',pk=pk)
    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="food-%s-costing.csv"' % food.pk
        writer = csv.writer(response)
        writer.writerow(['Орц','Нийлүүлэгч','Хэмжих нэгж','Багцад орох хэмжээ','Хадгалсан нэгжийн үнэ (₮)','Багцын өртөг (₮)'])
        for line in food.lines.select_related('ingredient__supplier'):
            name = line.ingredient.name
            supplier = line.ingredient.supplier.name
            writer.writerow(["'"+name if name.startswith(('=','+','-','@')) else name,"'"+supplier if supplier.startswith(('=','+','-','@')) else supplier,line.ingredient.unit,line.quantity,line.unit_price,line.cost])
        writer.writerow(['Unit ingredient cost (MNT)',food.unit_cost])
        return response
    return render_page()

@login_required
@require_http_methods(['GET','POST'])
def catalog(request,kind):
    supplier = kind == 'suppliers'
    formclass,model = (SupplierForm,Supplier) if supplier else (IngredientForm,Ingredient)
    form = formclass(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            form.save()
            return redirect(kind)
    return render(request,'catalog.html',{'kind':kind,'catalog_title':'Нийлүүлэгчид' if supplier else 'Орц','add_title':'Нийлүүлэгч нэмэх' if supplier else 'Орц нэмэх','records':model.objects.all(),'form':form,'can_edit':request.user.is_authenticated})

@login_required
@require_http_methods(['GET'])
def download_attachment(request,pk):
    activity = get_object_or_404(Activity.objects.select_related('gate0_file','gate1_file','gate2_file','gate3_file'),pk=pk)
    for relation in ('gate0_file', 'gate1_file', 'gate2_file', 'gate3_file'):
        uploaded = getattr(activity, relation, None)
        if uploaded:
            return attachment_response(uploaded.file, uploaded.original_filename)
    return attachment_response(activity.attachment,activity.attachment_name)


@login_required
@require_http_methods(['GET'])
def download_gate0_file(request,pk):
    uploaded=get_object_or_404(Gate0File,pk=pk)
    return attachment_response(uploaded.file,uploaded.original_filename)


@login_required
@require_http_methods(['GET'])
def download_gate1_file(request,pk):
    uploaded=get_object_or_404(Gate1File,pk=pk)
    return attachment_response(uploaded.file,uploaded.original_filename)


@login_required
@require_http_methods(['GET'])
def download_gate2_file(request,pk):
    uploaded=get_object_or_404(Gate2File,pk=pk)
    return attachment_response(uploaded.file,uploaded.original_filename)


@login_required
@require_http_methods(['GET'])
def download_gate3_file(request,pk):
    uploaded=get_object_or_404(Gate3File,pk=pk)
    return attachment_response(uploaded.file,uploaded.original_filename)


def attachment_response(file,filename):
    if not file: raise Http404
    try:
        opened = file.open('rb')
    except FileNotFoundError:
        raise Http404
    response = FileResponse(opened,as_attachment=True,filename=filename or 'attachment',content_type='application/octet-stream')
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-store'
    return response


@login_required
@require_http_methods(['GET'])
def process_picture(request,pk):
    picture = get_object_or_404(ProcessPicture,pk=pk)
    file = picture.thumbnail if request.GET.get('thumbnail') == '1' else picture.image
    try:
        opened = file.open('rb')
    except FileNotFoundError:
        raise Http404
    response = FileResponse(opened,content_type='image/png')
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-store'
    return response
