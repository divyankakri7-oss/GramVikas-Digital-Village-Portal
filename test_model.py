import pickle

# Load trained model
with open("complaint_model.pkl", "rb") as file:
    model = pickle.load(file)

# Test complaints
complaints = [
    "There is no drinking water in my village",
    "The road is full of potholes",
    "Electricity is not available",
    "The drainage system is blocked",
    "Garbage is not collected regularly",
    "Street lights are not working"
]

print("\n===== GRAMVIKAS AI PREDICTIONS =====\n")

for complaint in complaints:

    prediction = model.predict([complaint])

    print("Complaint:", complaint)
    print("Predicted Category:", prediction[0])
    print("----------------------------------")
