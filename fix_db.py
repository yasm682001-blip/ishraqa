with open('E:\\Ishraqa\\frontend\\src\\offline\\db.ts', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find and remove the corrupted version 7 (lines 134-140 approximately)
# and add it properly at the end of the version definitions

# First, let's find where version 6 ends
# Version 6 ends with:     });  (line 133)
# Then there's a } on line 135, then export const db on line 137

# The issue is that lines 134-140 are corrupted. Let me restructure.

# I'll rebuild the entire file content based on the original structure
# with the new version 7 added properly

# Read the full file
with open('E:\\Ishraqa\\frontend\\src\\offline\\db.ts', 'r', encoding='utf-8') as f:
    content = f.read()

# Replace the corrupted section
# The corrupted part is from line 133 to about line 140
# Let me find and replace the version 7 section

# Find "this.version(7).stores({" and remove it along with everything until the proper closing
v7_start = content.find('this.version(7).stores({')
if v7_start != -1:
    # Find the matching closing
    # Count braces to find the end
    after_v7 = content[v7_start:]
    brace_count = 0
    v7_end = -1
    for i, ch in enumerate(after_v7):
        if ch == '{':
            brace_count += 1
        elif ch == '}':
            brace_count -= 1
            if brace_count == 0 and i > 0:
                v7_end = v7_start + i + 1
                break
    
    if v7_end != -1:
        # Remove the corrupted version 7 and replace with proper version
        # We need to also fix the surrounding structure
        # The version 6 ends with "});" at line 108 (in original numbering)
        # Then there should be proper structure
        
        # Let me just remove the corrupted part and add it properly at the end
        # Actually, let me just remove lines 133-140 and fix the structure
        
# Better approach: let me just write the complete correct file
print('Will write complete file')
PYEOF