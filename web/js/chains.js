// How a supermarket chain is shown: its logo, or two letters for a chain added without a logo file.
// The logos are the chains' trademarks, used only to identify them; sources are in web/icons/chains/README.md.

const LOGO_FILES = {
  shufersal: "shufersal.svg", rami_levy: "rami_levy.png", victory: "victory.svg", yochananof: "yochananof.svg", osher_ad: "osher_ad.svg",
  tiv_taam: "tiv_taam.png", keshet_teamim: "keshet_teamim.png", mahsanei_hashuk: "mahsanei_hashuk.png",
  carrefour: "carrefour.png", super_bareket: "super_bareket.png", hatzi_hinam: "hatzi_hinam.png",
};

export const chainColor = (slug) => `var(--${slug.replaceAll("_", "-")}, var(--muted))`;

/** A small tile, always shown next to the chain's name, so screen readers skip it. */
export function chainLogo(h, slug, size = "") {
  const file = LOGO_FILES[slug];
  return h("span", { class: `chain-logo ${size}${file ? "" : " initials"}`, style: `--chain: ${chainColor(slug)}`, "aria-hidden": "true" },
    file ? h("img", { src: `icons/chains/${file}`, alt: "" }) : slug.slice(0, 2).toUpperCase());
}
