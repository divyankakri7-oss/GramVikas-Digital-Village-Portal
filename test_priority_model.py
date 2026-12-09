import pickle

# Load Trained Model
with open("priority_model.pkl", "rb") as file:
    model = pickle.load(file)

# Test Complaints
complaints = [
    "There is no drinking water supply in the entire village",
    "The drainage system is blocked near residential houses",
    "The public park needs better seating facilities",
    "Electric wires have fallen on the village road",
    "Several potholes need repair on the village road",
    "The community hall needs painting"
]

print("\n===== GRAMVIKAS AI PRIORITY PREDICTIONS =====\n")

for complaint in complaints:

    prediction = model.predict([complaint])[0]

    print("Complaint:", complaint)
    print("Predicted Priority:", prediction)
    print("----------------------------------")
