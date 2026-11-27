/* Artifact download helper respecting non-public policy. */
window.SMCDownloads = {
  openArtifact: function (path) {
    if (typeof window !== "undefined") window.open(path, "_blank", "noopener");
  }
};
