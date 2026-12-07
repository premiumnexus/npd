"""Official parties and editable per-gate access defaults."""
CATEGORY = 'Category Manager (MD)'
NPD = 'NPD / Product Developer'
SCIENCE = 'Food Science'
PURCHASING = 'Purchasing / Supply Chain'
PRODUCER = 'Producer'
QA = 'QA'
MARKETING = 'Marketing'
PLANNING = 'FF Planning'
MANAGER = 'Fresh Food Manager'
DIRECTOR = 'Merchandising Director'
NPD_MANAGER = 'NPD Product Manager'
HEAD_OF_PRODUCTION = 'Head of Production'
CORE_APPROVAL_ROLES = (NPD_MANAGER, MANAGER, HEAD_OF_PRODUCTION)
APPROVAL_ROLES = CORE_APPROVAL_ROLES + (DIRECTOR,)
PARTIES = [NPD_MANAGER,CATEGORY,NPD,SCIENCE,PURCHASING,PRODUCER,QA,MARKETING,PLANNING,MANAGER,HEAD_OF_PRODUCTION,DIRECTOR]
EDITORS = {
    'gate0':[CATEGORY,SCIENCE,PURCHASING,PRODUCER,QA,MARKETING,PLANNING],
    'gate1':[NPD,SCIENCE,PURCHASING,PRODUCER,QA,MARKETING],
    'gate2':[CATEGORY,NPD,SCIENCE,PURCHASING,PRODUCER,QA,MARKETING,PLANNING],
    'launch':[SCIENCE,QA,PLANNING],
    'gate3':[CATEGORY,NPD,SCIENCE,QA,MARKETING,PLANNING],
}
SUBMITTERS = {'gate0':CATEGORY,'gate1':NPD,'gate2':NPD,'launch':PLANNING,'gate3':CATEGORY}


def required_approval_roles(stage):
    return CORE_APPROVAL_ROLES + ((DIRECTOR,) if stage in ('gate2','gate3') else ())


def GateAccessQuery(user,stage,permission):
    """Legacy access rows no longer restrict process editing or submission."""
    if not user.is_authenticated: return False
    if permission in ('can_edit','can_submit'): return True
    role={'can_manager_decide':MANAGER,'can_director_decide':DIRECTOR}.get(permission)
    if role == DIRECTOR and stage not in ('gate2','gate3'): return False
    return bool(role and user.groups.filter(name=role).exists())


def access(user,food,permission):
    return not food.completed and GateAccessQuery(user,food.stage,permission)


def approval_status(food):
    saved={item.role:item for item in food.gate_approvals.filter(stage=food.stage)}
    return [{'role':role,'approved':role in saved,'approval':saved.get(role)} for role in required_approval_roles(food.stage)]


def context(user,food):
    active=bool(user.is_authenticated and not food.completed)
    pending=food.review_status!='draft'
    required=required_approval_roles(food.stage)
    roles=list(user.groups.filter(name__in=required).values_list('name',flat=True)) if active else []
    approvals=approval_status(food)
    available=[row['role'] for row in approvals if row['role'] in roles and not row['approved']]
    return {'editable':active,'can_manage_launch':active,'can_submit':active and not pending,
            'can_qa':False,'can_decide':active and pending and bool(available),
            'can_return':active and pending and bool(roles),'can_escalate':False,
            'approval_roles':available,'gate_approvals':approvals,'required_approval_count':len(required)}


def invalidate_approvals(food):
    food.gate_approvals.filter(stage=food.stage).delete()


REQUIRED_MESSAGE='Заавал бөглөх ёстой'


def submission_form(food):
    """Bind the saved gate data to its form in submission mode (Gate 0-3 only)."""
    if food.stage == 'gate0': from .gate0 import Gate0Form as form_class,initial_brief
    elif food.stage == 'gate1': from .gate1 import Gate1Form as form_class,initial_brief
    elif food.stage == 'gate2': from .gate2 import Gate2Form as form_class,initial_brief
    elif food.stage == 'gate3': from .gate3 import Gate3Form as form_class,initial_brief
    else: return None
    saved=initial_brief(food)
    form=form_class(saved,initial=saved,food=food,submission=True)
    for field in form.fields.values():
        field.error_messages={**field.error_messages,'required':REQUIRED_MESSAGE}
    return form


def validate_gate(user,food):
    if food.stage == 'gate0':
        from django.utils import timezone
        validation=submission_form(food)
        if not validation.is_valid():
            return 'Оруулсан мэдээллийн төрлийг шалгана уу: '+ '; '.join('%s: %s' % (validation.fields[key].label if key in validation.fields else key,', '.join(errors)) for key,errors in validation.errors.items())
        if not food.gate0_submitted_at: food.gate0_submitted_at=timezone.now()
    elif food.stage == 'gate1':
        validation=submission_form(food)
        if not validation.is_valid():
            return 'Оруулсан мэдээллийг шалгана уу: '+ '; '.join('%s: %s' % (validation.fields[key].label if key in validation.fields else 'Жор ба өртөг',', '.join(errors)) for key,errors in validation.errors.items())
    elif food.stage == 'gate2':
        validation=submission_form(food)
        if not validation.is_valid():
            return 'Оруулсан мэдээллийг шалгана уу: '+ '; '.join('%s: %s' % (validation.fields[key].label if key in validation.fields else 'Gate 2',', '.join(errors)) for key,errors in validation.errors.items())
    elif food.stage == 'gate3':
        validation=submission_form(food)
        if not validation.is_valid():
            return 'Оруулсан мэдээллийн төрлийг шалгана уу: '+ '; '.join('%s: %s' % (validation.fields[key].label if key in validation.fields else key,', '.join(errors)) for key,errors in validation.errors.items())
    elif food.stage == 'launch':
        from .launch import CHECKPOINT_DAYS,CheckpointForm
        for day in CHECKPOINT_DAYS:
            validation=CheckpointForm({},day=day,food=food,user=user,submission=True)
            if not validation.is_valid():
                return 'Day %s: '%day+ '; '.join('%s: %s' % (validation.fields[key].label if key in validation.fields else key,', '.join(errors)) for key,errors in validation.errors.items())
        from .launch import validate_launch_decision
        validation=validate_launch_decision(food)
        if not validation.is_valid():
            return 'Шийдвэр: '+ '; '.join(str(error) for errors in validation.errors.values() for error in errors)


def transition(user,food,action,note,role=None):
    """The caller must hold the food row lock for this transaction."""
    from .models import STAGES,Activity,GateApproval
    rights=context(user,food)
    previous_stage,previous_review=food.stage,food.review_status
    if action=='submit':
        if not rights['can_submit']: return 'This gate is already in review or is complete.'
        error=validate_gate(user,food)
        if error: return error
        invalidate_approvals(food)
        food.review_status='manager'
        description='Submitted for approval: '+', '.join(required_approval_roles(food.stage))
    elif action=='approve':
        if not rights['can_decide']: return 'Only the designated roles for this gate can approve it.'
        if role is None and len(rights['approval_roles'])==1: role=rights['approval_roles'][0]
        if role not in rights['approval_roles']: return 'Select an eligible approval role.'
        error=validate_gate(user,food)
        if error: return error
        GateApproval.objects.create(food=food,stage=food.stage,role=role,actor=user,note=note)
        description='Approved by '+role
        if all(row['approved'] for row in approval_status(food)):
            keys=[key for key,_ in STAGES]
            if food.stage=='gate3': food.completed=True
            else: food.stage=keys[keys.index(food.stage)+1]
            food.review_status='draft'
            # Re-entering a gate always requires fresh approvals.
            if not food.completed: invalidate_approvals(food)
            description+=' - All required roles approved'
    elif action=='return':
        if not rights['can_return']: return 'Only the designated approvers can return a gate for changes.'
        if not note: return 'Enter a reason for returning this gate.'
        invalidate_approvals(food)
        food.review_status='draft'
        description='Returned for changes'
    else:
        return 'Unsupported workflow action.'
    food.save()
    activity=Activity.objects.create(food=food,actor=user,text=description+(' - '+note if note else ''))
    from .timing import record_transition
    event=record_transition(food,user,action,previous_stage,previous_review,activity)
    from .notifications import queue_gate_notifications
    queue_gate_notifications(event)
