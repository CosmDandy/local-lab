// Capture the tab shortcuts before Homepage opens Quick Launch on the same keys.
document.addEventListener("keydown", (event) => {
    const { key, target } = event;
    if (key !== "1" && key !== "2") return;
    if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (!(target instanceof Element) || target.isContentEditable || target.closest("input, textarea, select")) return;

    const tab = document.querySelectorAll('#myTab button[role="tab"]')[Number(key) - 1];
    if (!tab) return;

    event.preventDefault();
    event.stopPropagation();
    if (!event.repeat) tab.click();
}, { capture: true });

// Quick Launch ignores keys while a control has focus; preserve focus for keyboard activations.
document.addEventListener("click", (event) => {
    if (event.detail === 0 || !(event.target instanceof Element)) return;
    if (!event.target.closest('#myTab button[role="tab"], button[aria-expanded]:has(.service-group-name)')) return;

    document.getElementById("inner_wrapper")?.focus({ preventScroll: true });
});

// Quick Launch ignores ordinary keys from controls that retain focus when returning to the browser.
document.addEventListener("keydown", (event) => {
    const { key, target } = event;
    if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (!/^[\p{L}\p{N}_!]$/u.test(key)) return;
    if (!(target instanceof Element) || target.isContentEditable || !target.matches("#inner_wrapper :is(a[href], button)")) return;

    const wrapper = document.getElementById("inner_wrapper");
    // Open Quick Launch via its page handler, but let the original key type into it.
    event.stopPropagation();
    wrapper.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
}, { capture: true });
