// Decorative backgrounds live in custom.css so they appear before hydration.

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
