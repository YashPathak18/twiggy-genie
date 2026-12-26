export const DISH_FALLBACK = "/images/fallback/unavailable.webp";
const FILES = new Set("aloo-paratha bhel-puri butter_chicken chettinad-chicken chicken-kathi-roll chilli-paneer chocolate-brownie chole-bature crab-masala dabeli dal-makhani egg-biryani egg-fried-rice fish-fry fruit-custard grilled-chicken-bowl gulabjamun hyderabadi-chicken-biryani idli-sambar jeera-rice kadai-paneer kung-pao-chicken lemon-rice masala-dosa medu-vada millet-khichdi mutton-biryani mysore-masala-dosa paneer-biryani paneer-butter-masala paneer-tikka-salad pani-puri pav-bhaji peanut-chikki prawn-curry quinoa-salad rasmalai rava-upma rogan-josh schezwan-fried-rice sprouts-chaat vada-pav veg-dum-biryani veg-hakka-noodles veg-manchurian veg-thali-coastal".split(" "));
const ALIAS: Record<string, string> = { "butter-chicken": "butter_chicken", "chole-bhature": "chole-bature", "gulab-jamun": "gulabjamun" };
// Wrong photos (thali shows fish; chilli paneer shows wraps). Remove a name here once its file is replaced.
const HELD = new Set(["veg-thali-coastal", "chilli-paneer"]);

export function getDishImage(name: string): string {
  const slug = name.toLowerCase().replace(/\((regular|large|special|combo)\)/g, "").replace(/[()]/g, " ").trim().split(/\s+/).join("-");
  const file = ALIAS[slug] ?? slug;
  return FILES.has(file) && !HELD.has(file) ? `/images/dishes/${file}.webp` : DISH_FALLBACK;
}
