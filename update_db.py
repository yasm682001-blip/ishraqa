with open('E:\\Ishraqa\\frontend\\src\\offline\\db.ts', 'r', encoding='utf-8') as f:
    content = f.read()

# Add version 7 after version 6 stores
v7_stores = '''
    this.version(7).stores({
      academicProfiles: \"id, user_id, school_name, academic_stage, major, goal_for_season, exam_mode_active, notes, created_at, updated_at\",
      examResults: \"id, user_id, subject, exam_name, score, max_score, exam_date, notes, created_at, updated_at\",
      weeklyStudyPlans: \"id, user_id, week_start, plan_json, exam_mode_active, status, created_at, updated_at\",
      adminRolesTasks: \"id, youth_id, assigned_by, role_title, task_description, due_date, completion_status, discipline_score, created_at, updated_at\",
      educatorFollowupRecords: \"id, educator_id, supervisor_id, session_date, self_balance_notes, training_needs, group_challenges, action_plan, confidentiality_level, created_at, updated_at\"
    });
'''

# Find the position after "this.version(6).stores({" and insert v7
insertion_point = content.find('this.version(6).stores({')
if insertion_point != -1:
    # Find the end of version 6 stores (the closing });
    # Start from insertion_point and find the matching closing
    remaining = content[insertion_point:]
    # Count braces to find the end
    brace_count = 0
    end_pos = -1
    for i, ch in enumerate(remaining):
        if ch == '{':
            brace_count += 1
        elif ch == '}':
            brace_count -= 1
            if brace_count == 0 and i > 0:
                end_pos = insertion_point + i + 1
                break
    
    if end_pos != -1:
        # Insert version 7 after version 6
        new_content = content[:end_pos] + v7_stores + content[end_pos:]
        with open('E:\\Ishraqa\\frontend\\src\\offline\\db.ts', 'w', encoding='utf-8') as f:
            f.write(new_content)
        print('db.ts updated successfully')
    else:
        print('Could not find end of version 6')
else:
    print('Could not find version 6 pattern')