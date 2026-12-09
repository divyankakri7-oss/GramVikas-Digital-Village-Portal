import pandas as pd
import pickle

from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.metrics import accuracy_score, classification_report


# Load Dataset
data = pd.read_csv("priority_dataset.csv")

print("Dataset Loaded Successfully!")
print("Total Complaints:", len(data))

# Separate Input and Output
X = data["complaint"]
y = data["priority"]

# Split Dataset
X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.25,
    random_state=42,
    stratify=y
)

# Create ML Pipeline
model = Pipeline([
    ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
    ("classifier", LogisticRegression(max_iter=1000))
])

# Train Model
model.fit(X_train, y_train)

# Test Model
predictions = model.predict(X_test)

accuracy = accuracy_score(y_test, predictions)

print("\n================================")
print("GRAMVIKAS PRIORITY MODEL TRAINED")
print("================================")

print("Model Accuracy:", round(accuracy * 100, 2), "%")

print("\nClassification Report:")
print(classification_report(y_test, predictions, zero_division=0))

# Save Model
with open("priority_model.pkl", "wb") as file:
    pickle.dump(model, file)

print("\nPriority Model Saved Successfully!")
print("File: priority_model.pkl")
