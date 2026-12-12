/**
 * Style 2 footer: the giant thin wordmark bleeding off the bottom edge, tone-on-tone so it is
 * felt more than read.
 */
export function WordmarkFooter() {
  return (
    <footer data-reveal className="-mx-6 mt-16 overflow-hidden pb-[env(safe-area-inset-bottom)]">
      <p
        aria-hidden="true"
        className="-mb-[0.22em] text-center leading-[0.8] font-extralight tracking-[-0.06em] text-ink/[0.07] select-none"
        style={{ fontSize: "min(31vw, 140px)" }}
      >
        lawtion
      </p>
    </footer>
  );
}
