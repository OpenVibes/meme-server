// One draft per meme, kept in this browser until it is started over.

const key = (id) => `memeserver.draft.${id}`;

export function loadDraft(memeId) {
  try {
    const d = JSON.parse(localStorage.getItem(key(memeId)));
    return d?.v === 1 && Array.isArray(d.layers) ? d : null;
  } catch {
    return null;
  }
}

export function saveDraft(memeId, recipe) {
  try {
    localStorage.setItem(key(memeId), JSON.stringify(recipe));
  } catch {
    // Storage is full or blocked: the Studio still works, it just forgets on reload.
  }
}

