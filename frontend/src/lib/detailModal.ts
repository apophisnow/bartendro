const key = "bartendro.drinkDetailsModal";

export function detailModalEnabled() {
  try {
    return localStorage.getItem(key) === "1";
  } catch {
    return false;
  }
}

export function setDetailModal(enabled: boolean) {
  localStorage.setItem(key, enabled ? "1" : "0");
}
