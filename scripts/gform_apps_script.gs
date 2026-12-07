// Template Google Apps Script untuk meneruskan file PDF dari Google Form ke Backend
// Pasang trigger: onFormSubmit pada Google Sheet hasil Google Form.

const BACKEND_UPLOAD_URL = "https://DOMAIN-SERVER-KAMU/api/upload";

function onFormSubmit(e) {
  const responses = e.namedValues;
  const teamName = (responses["Nama Tim"] && responses["Nama Tim"][0]) || "Tim Tanpa Nama";
  const fileUrl = responses["Upload Proposal PDF"] && responses["Upload Proposal PDF"][0];
  if (!fileUrl) return;

  const match = fileUrl.match(/[-\w]{25,}/);
  if (!match) return;

  const fileId = match[0];
  const fileBlob = DriveApp.getFileById(fileId).getBlob();

  const payload = {
    team_name: teamName,
    files: fileBlob
  };

  UrlFetchApp.fetch(BACKEND_UPLOAD_URL, {
    method: "post",
    payload: payload,
    muteHttpExceptions: true
  });
}
