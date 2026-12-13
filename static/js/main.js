/**
 * FINDBACK — Minimal UI interactions (sidebar drawer, tag preview, image preview)
 */
document.addEventListener("DOMContentLoaded", function () {
    // Initialize Lucide icons
    if (window.lucide && typeof window.lucide.createIcons === "function") {
        window.lucide.createIcons();
    }

    // Mobile sidebar drawer toggle
    const sidebar = document.getElementById("fbSidebar");
    const backdrop = document.getElementById("fbSidebarBackdrop");
    const toggleBtn = document.getElementById("fbSidebarToggle");

    function closeSidebar() {
        if (sidebar) sidebar.classList.remove("open");
        if (backdrop) backdrop.classList.remove("open");
    }

    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener("click", function () {
            sidebar.classList.toggle("open");
            if (backdrop) backdrop.classList.toggle("open");
        });
    }

    if (backdrop) {
        backdrop.addEventListener("click", closeSidebar);
    }

    // Live comma-separated tag preview on Report Item page
    const tagsInput = document.getElementById("tagsInput");
    const tagsPreview = document.getElementById("tagsPreview");
    if (tagsInput && tagsPreview) {
        const renderTags = function () {
            const raw = tagsInput.value
                .split(",")
                .map((t) => t.trim().toLowerCase())
                .filter((t, idx, arr) => t.length > 0 && arr.indexOf(t) === idx);

            tagsPreview.innerHTML = "";
            if (raw.length === 0) {
                const hint = document.createElement("span");
                hint.className = "fb-help-text";
                hint.textContent = "Matching keywords appear here as tags...";
                tagsPreview.appendChild(hint);
                return;
            }
            raw.forEach(function (tag) {
                const pill = document.createElement("span");
                pill.className = "fb-tag matched";
                pill.textContent = "#" + tag;
                tagsPreview.appendChild(pill);
            });
        };

        tagsInput.addEventListener("input", renderTags);
        renderTags();
    }

    // Image upload preview on Report Item page
    const imageInput = document.getElementById("itemImage");
    const imagePreviewBox = document.getElementById("imagePreviewBox");
    const imagePreviewImg = document.getElementById("imagePreviewImg");
    const imageFileInfo = document.getElementById("imageFileInfo");

    if (imageInput && imagePreviewBox && imagePreviewImg) {
        imageInput.addEventListener("change", function () {
            const file = imageInput.files && imageInput.files[0];
            if (!file) {
                imagePreviewBox.style.display = "none";
                return;
            }
            const maxBytes = 5 * 1024 * 1024;
            if (file.size > maxBytes) {
                imageFileInfo.textContent = "File exceeds 5 MB limit. Please choose a smaller image.";
                imageFileInfo.style.color = "#8E4722";
                imagePreviewImg.style.display = "none";
                imagePreviewBox.style.display = "block";
                return;
            }
            const reader = new FileReader();
            reader.onload = function (evt) {
                imagePreviewImg.src = evt.target.result;
                imagePreviewImg.style.display = "block";
                imageFileInfo.textContent = file.name + " (" + Math.round(file.size / 1024) + " KB)";
                imageFileInfo.style.color = "";
                imagePreviewBox.style.display = "block";
            };
            reader.readAsDataURL(file);
        });
    }
});
