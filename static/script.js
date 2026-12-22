document.addEventListener("DOMContentLoaded", function () {

    console.log("GramVikas JavaScript Loaded Successfully");

    // CHECK CHART.JS
    if (typeof Chart === "undefined") {
        console.error("Chart.js is not loaded!");
        return;
    }

    // STATUS CHART
    const statusData = window.statusStats || [];

    const statusCanvas = document.getElementById("statusChart");

    if (statusCanvas && statusData.length > 0) {

        new Chart(statusCanvas, {
            type: "doughnut",

            data: {
                labels: statusData.map(item => item.status),

                datasets: [{
                    data: statusData.map(item => Number(item.total)),
                    backgroundColor: [
                        "#f39c12",
                        "#3498db",
                        "#2ecc71"
                    ]
                }]
            },

            options: {
                responsive: true,
                maintainAspectRatio: false
            }
        });

    }

    // CATEGORY CHART
    const categoryData = window.categoryStats || [];

    const categoryCanvas = document.getElementById("categoryChart");

    if (categoryCanvas && categoryData.length > 0) {

        new Chart(categoryCanvas, {
            type: "bar",

            data: {
                labels: categoryData.map(item => item.category),

                datasets: [{
                    label: "Number of Complaints",
                    data: categoryData.map(item => Number(item.total)),
                    backgroundColor: "#3498db"
                }]
            },

            options: {
                responsive: true,
                maintainAspectRatio: false,

                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            precision: 0
                        }
                    }
                }
            }
        });

    }

});
// =====================================
// GRAMVIKAS MOBILE NAVBAR
// =====================================

document.addEventListener("DOMContentLoaded", function () {

    const menuBtn = document.getElementById("menuBtn");
    const navigation = document.getElementById("navigation");

    if (menuBtn && navigation) {

        menuBtn.addEventListener("click", function () {

            navigation.classList.toggle("active");

            if (navigation.classList.contains("active")) {
                menuBtn.innerHTML = "✕";
            } else {
                menuBtn.innerHTML = "☰";
            }

        });

        // Close menu after clicking a link

        navigation.querySelectorAll("a").forEach(function (link) {

            link.addEventListener("click", function () {

                navigation.classList.remove("active");
                menuBtn.innerHTML = "☰";

            });

        });

    }

});


// =====================================
// GRAMVIKAS HOMEPAGE HELP DESK CHAT
// =====================================

async function sendQuestion() {

    const input = document.getElementById("userQuestion");
    const chatArea = document.getElementById("chatArea");

    if (!input || !chatArea) return;

    const message = input.value.trim();

    if (!message) return;

    // USER MESSAGE
    const userDiv = document.createElement("div");
    userDiv.className = "user-message";
    userDiv.textContent = message;

    chatArea.appendChild(userDiv);

    input.value = "";

    chatArea.scrollTop = chatArea.scrollHeight;

    // BOT LOADING
    const loadingDiv = document.createElement("div");
    loadingDiv.className = "bot-message";
    loadingDiv.textContent = "कृपया प्रतीक्षा करें...";

    chatArea.appendChild(loadingDiv);

    chatArea.scrollTop = chatArea.scrollHeight;

    try {

        const response = await fetch("/assistant-reply", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                message: message
            })
        });

        if (!response.ok) {
            throw new Error("Server error");
        }

        const data = await response.json();

        loadingDiv.textContent =
            data.reply || "अभी जवाब उपलब्ध नहीं है।";

        chatArea.scrollTop = chatArea.scrollHeight;

    } catch (error) {

        loadingDiv.textContent =
            "Assistant se connect nahi ho pa raha. Please try again.";

        chatArea.scrollTop = chatArea.scrollHeight;

    }
}


// SUGGESTION BUTTON
function askQuestion(question) {

    const input = document.getElementById("userQuestion");

    if (!input) return;

    input.value = question;

    sendQuestion();
}
// =====================================
// HINDI - ENGLISH LANGUAGE TOGGLE
// =====================================

document.addEventListener("DOMContentLoaded", function () {

    const languageToggle = document.getElementById("languageToggle");

    if (!languageToggle) return;

    let currentLanguage =
        localStorage.getItem("gramvikasLanguage") || "en";

    function changeLanguage(language) {

        currentLanguage = language;

        document.documentElement.lang =
            language === "hi" ? "hi" : "en";

        document.querySelectorAll("[data-en][data-hi]").forEach(function (element) {

            element.textContent = element.getAttribute(
                language === "hi" ? "data-hi" : "data-en"
            );

        });

        document.querySelectorAll(
            "[data-en-placeholder][data-hi-placeholder]"
        ).forEach(function (element) {

            element.placeholder = element.getAttribute(
                language === "hi"
                    ? "data-hi-placeholder"
                    : "data-en-placeholder"
            );

        });

        languageToggle.textContent =
            language === "hi" ? "English" : "हिंदी";

        localStorage.setItem("gramvikasLanguage", language);
    }

    languageToggle.addEventListener("click", function () {

        changeLanguage(
            currentLanguage === "en" ? "hi" : "en"
        );

    });

    changeLanguage(currentLanguage);

});
/* ==================================
   WEBSITE FEEDBACK STATUS
================================== */

document.addEventListener("DOMContentLoaded", function () {

    const params = new URLSearchParams(window.location.search);
    const status = params.get("feedback");
    const message = document.getElementById("feedbackMessage");

    if (!message || !status) return;

    if (status === "success") {
        message.textContent =
            "Thank you! Your feedback has been sent successfully.";
        message.style.color = "green";
    }
    else if (status === "error") {
        message.textContent =
            "Sorry! Feedback could not be sent. Please try again.";
        message.style.color = "red";
    }

    window.history.replaceState(
        {},
        document.title,
        window.location.pathname + window.location.hash
    );

});
