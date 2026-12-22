// Вставьте адрес общего репозитория между кавычками после публикации.
const repositoryUrl = "";
const publishedRepo = /^([a-z0-9-]+)\.github\.io$/i.exec(location.hostname);
const projectSlug = location.pathname.split("/").filter(Boolean)[0];
const fromPages = publishedRepo && projectSlug && projectSlug !== "web" && /^[\w.-]+$/.test(projectSlug)
  ? "https://github.com/" + publishedRepo[1] + "/" + projectSlug : "";
const repo = (repositoryUrl || fromPages).replace(/\/+$/, "");
window.PROJECT_LINKS = {
  "repository": repo,
  "commits": repo ? repo + "/commits" : "",
  "participants": []
};

const sqlFile = document.querySelector('#materials a[href$="queries.sql"]');
if (sqlFile) {
  sqlFile.download = "queries.sql";
  const view = document.createElement("a");
  view.href = sqlFile.href;
  view.target = "_blank";
  view.rel = "noopener";
  view.innerHTML = "<strong>Открыть текст SQL</strong><span>Q1–Q8 в новой вкладке ↗</span>";
  sqlFile.after(view);
}

window.addEventListener("DOMContentLoaded", () => {
  const queryText = window.PROJECT_DATA?.source_code?.["sql/queries.sql"];
  if (sqlFile && queryText) {
    sqlFile.href = URL.createObjectURL(new Blob([queryText], {type: "text/plain;charset=utf-8"}));
  }
});
