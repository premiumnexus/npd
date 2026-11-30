"""Show the three mandatory gate approvals."""
from .workflow import approval_status


def role_progress(food):
    return [{'key':row['role'],'roles':[row['role']],'task':'Gate approval',
             'conditional':False,'state':'done' if row['approved'] else 'current' if food.review_status!='draft' else 'upcoming'}
            for row in approval_status(food)]
