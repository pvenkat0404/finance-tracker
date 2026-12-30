// Personal Finance Tracker - Frontend Utilities

document.addEventListener("DOMContentLoaded", () => {
    // -------- Light / Dark Mode Toggle --------
    const html = document.documentElement;
    const savedTheme = localStorage.getItem("ft-theme") || "light";
    html.setAttribute("data-theme", savedTheme);

    const updateThemeIcons = (theme) => {
        document.querySelectorAll(".theme-toggle-btn i").forEach((icon) => {
            icon.className = theme === "dark" ? "bi bi-sun-fill" : "bi bi-moon-stars-fill";
        });
    };
    updateThemeIcons(savedTheme);

    document.querySelectorAll(".theme-toggle-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
            const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
            html.setAttribute("data-theme", next);
            localStorage.setItem("ft-theme", next);
            updateThemeIcons(next);
        });
    });

    // -------- Mobile Sidebar Toggle --------
    const sidebar = document.getElementById("appSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    const toggleBtn = document.getElementById("sidebarToggleBtn");

    if (sidebar && backdrop && toggleBtn) {
        const closeSidebar = () => {
            sidebar.classList.remove("show");
            backdrop.classList.remove("show");
        };
        toggleBtn.addEventListener("click", () => {
            sidebar.classList.toggle("show");
            backdrop.classList.toggle("show");
        });
        backdrop.addEventListener("click", closeSidebar);
    }

    // -------- Auto-dismiss alerts after 5 seconds --------
    document.querySelectorAll(".alert-dismissible.auto-dismiss").forEach((alertEl) => {
        setTimeout(() => {
            if (window.bootstrap && bootstrap.Alert) {
                bootstrap.Alert.getOrCreateInstance(alertEl).close();
            }
        }, 5000);
    });
});
