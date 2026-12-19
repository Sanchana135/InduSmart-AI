/**
 * INDUSMART AI — Global UI interactions & helpers
 */

document.addEventListener("DOMContentLoaded", () => {
  // Mobile sidebar toggle
  const sidebar = document.getElementById("appSidebar");
  const toggleBtn = document.getElementById("sidebarToggle");
  const backdrop = document.getElementById("sidebarBackdrop");

  function closeSidebar() {
    if (sidebar) sidebar.classList.remove("open");
    if (backdrop) backdrop.classList.remove("show");
  }

  if (toggleBtn && sidebar) {
    toggleBtn.addEventListener("click", () => {
      sidebar.classList.toggle("open");
      if (backdrop) backdrop.classList.toggle("show");
    });
  }

  if (backdrop) {
    backdrop.addEventListener("click", closeSidebar);
  }

  // Automatic loading indicator on forms marked with data-loading
  document.querySelectorAll("form[data-loading]").forEach((form) => {
    form.addEventListener("submit", () => {
      const submitBtn = form.querySelector('button[type="submit"]');
      if (submitBtn && !submitBtn.classList.contains("btn-loading")) {
        const loadingText = submitBtn.getAttribute("data-loading-text") || "Processing...";
        submitBtn.classList.add("btn-loading");
        submitBtn.innerHTML = `<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>${loadingText}`;
      }
    });
  });

  // Auto-dismiss non-danger flash alerts after 6 seconds
  document.querySelectorAll(".alert.auto-dismiss").forEach((alertEl) => {
    setTimeout(() => {
      if (typeof bootstrap !== "undefined" && bootstrap.Alert) {
        const bsAlert = bootstrap.Alert.getOrCreateInstance(alertEl);
        bsAlert.close();
      } else {
        alertEl.remove();
      }
    }, 6000);
  });

  // Fill demo login credentials helper
  const fillDemoBtn = document.getElementById("fillDemoCreds");
  if (fillDemoBtn) {
    fillDemoBtn.addEventListener("click", () => {
      const emailInput = document.getElementById("email");
      const pwInput = document.getElementById("password");
      if (emailInput) emailInput.value = "admin@indusmart.ai";
      if (pwInput) pwInput.value = "InduSmart@2026";
    });
  }

  // CSV file name preview
  const csvInput = document.getElementById("csvFileInput");
  const csvLabel = document.getElementById("csvFileName");
  if (csvInput && csvLabel) {
    csvInput.addEventListener("change", () => {
      if (csvInput.files && csvInput.files.length > 0) {
        csvLabel.textContent = `Selected: ${csvInput.files[0].name}`;
      } else {
        csvLabel.textContent = "No file selected";
      }
    });
  }
});
