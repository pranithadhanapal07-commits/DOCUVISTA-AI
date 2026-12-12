from backend.deadline_detector import detect_deadlines

sample_document = """
RENTAL AGREEMENT

Agreement start date: 1 January 2027.
Monthly rent payment deadline: 5 January 2027.
Agreement expiry date: 31 December 2027.
Security deposit must be paid before 10 January 2027.
"""

result = detect_deadlines(sample_document)

print("\nDOCUVISTA AI - DEADLINE DETECTION")
print("================================")
print(result)