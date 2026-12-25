/**
 * CSP-safe helper for transcript selector navigation on the Reports hub.
 */
document.addEventListener("DOMContentLoaded", () => {
  const select = document.getElementById("transcriptStudentSelect");
  const htmlBtn = document.getElementById("openTranscriptHtml");
  const pdfBtn = document.getElementById("openTranscriptPdf");
  if (!select) return;

  if (htmlBtn) {
    htmlBtn.addEventListener("click", () => {
      if (select.value) window.location.href = `/reports/transcript/${select.value}/`;
    });
  }
  if (pdfBtn) {
    pdfBtn.addEventListener("click", () => {
      if (select.value) window.location.href = `/reports/transcript/${select.value}/?format=pdf`;
    });
  }
});
