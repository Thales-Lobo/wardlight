/**
 * Scroll a horizontally scrolling tab bar just enough to show its active tab (the bar hides its
 * scrollbar, docs/DESIGN.md "Global structure"). Does nothing when the tab is already visible.
 */
export function revealActiveTab(bar: HTMLElement): void {
  const active = bar.querySelector<HTMLElement>('[aria-current="page"]');
  if (active === null) return;
  const visible = bar.getBoundingClientRect();
  const tab = active.getBoundingClientRect();
  if (tab.left < visible.left) {
    bar.scrollLeft -= visible.left - tab.left;
  } else if (tab.right > visible.right) {
    bar.scrollLeft += tab.right - visible.right;
  }
}
