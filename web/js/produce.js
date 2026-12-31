// Drawings for loose fruit and vegetables, which have no barcode of their own and so no photo.
// produceArt(product) picks one from the Hebrew name; no page code here (tested in test/unit/test_produce_art.py).

const LEAF = "#4B8B57";
const STEM = "#7A5B3C";
const line = (d, color, width = 5) => `<path d="${d}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round"/>`;
const dots = (points, color, r) => `<g fill="${color}">${points.map(([x, y]) => `<circle cx="${x}" cy="${y}" r="${r}"/>`).join("")}</g>`;
const round = (fill, shine) => `<circle cx="50" cy="56" r="37" fill="${fill}"/>${line("M24 50Q26 36 38 30", shine)}`;
const leafTop = `<path d="M50 22Q56 4 78 8Q74 26 50 22Z" fill="${LEAF}"/>${line("M50 26V14", STEM, 4)}`;

// Each takes the variety's colours: [main, shine or detail].
const ART = {
  tomato: ([fill, shine]) => `<path d="M50 30C78 18 94 36 92 58C90 80 72 92 50 92S10 80 8 58C6 36 22 18 50 30Z" fill="${fill}"/><path d="M50 36L27 38L40 27L36 15L49 22L56 8L60 23L74 22L64 32L70 42Z" fill="${LEAF}"/>${line("M20 54Q21 45 28 42", shine)}`,
  cherryTomato: ([fill, shine]) => `${line("M14 16Q50 10 84 24M34 14L30 34M62 16L70 40M48 14L50 52", LEAF, 4)}<g fill="${fill}"><circle cx="28" cy="48" r="17"/><circle cx="73" cy="54" r="17"/><circle cx="50" cy="73" r="18"/></g>${line("M19 46Q20 40 25 38M64 52Q65 46 70 44M40 71Q41 64 47 62", shine, 4)}`,
  cucumber: () => `<path d="M12 74C4 60 20 52 38 40S66 10 82 14S94 38 78 54S24 96 12 74Z" fill="#4F9150"/>${line("M24 70Q46 58 72 30", "#8CC27F", 4)}${dots([[34, 74], [50, 64], [66, 52], [80, 34]], "#2F6B3A", 2.4)}`,
  pepper: ([fill, shine]) => `<path d="M50 30C70 18 90 30 88 52C86 76 74 94 62 92Q56 90 50 93Q44 90 38 92C26 94 14 76 12 52C10 30 30 18 50 30Z" fill="${fill}"/>${line("M37 34Q32 60 40 84M63 34Q68 60 60 84", shine, 3)}${line("M50 30Q48 16 58 8", LEAF, 8)}<path d="M34 28Q50 20 66 28Q50 38 34 28Z" fill="${LEAF}"/>`,
  hotPepper: ([fill, shine]) => `<path d="M66 24C86 34 74 66 50 80Q30 92 10 88Q34 78 42 58C48 42 50 22 66 24Z" fill="${fill}"/>${line("M66 38Q66 56 48 70", shine, 4)}${line("M68 26Q70 14 82 10", LEAF, 8)}`,
  onion: ([fill, detail]) => `<path d="M50 14Q52 30 66 36C86 44 94 58 84 74C76 88 24 88 16 74C6 58 14 44 34 36Q48 30 50 14Z" fill="${fill}"/>${line("M50 34Q30 54 40 82M50 34Q70 54 60 82M50 34V84", detail, 3)}${line("M44 86L40 94M50 86V95M56 86L60 94", "#B9925B", 3)}`,
  potato: ([fill, detail]) => `<path d="M16 62C8 40 28 24 50 26S92 34 90 58S66 88 44 84S20 76 16 62Z" fill="${fill}"/>${line("M32 48Q36 44 41 47M58 40Q63 37 67 41M52 66Q57 62 62 66M70 58Q74 55 78 59M30 66Q34 63 38 66", detail, 3)}`,
  sweetPotato: () => `<path d="M6 66Q22 42 46 34T94 26Q84 54 62 68T6 66Z" fill="#C8643F"/>${line("M30 56Q35 52 40 54M54 46Q59 42 64 45M48 64Q52 60 57 62", "#8F3F26", 3)}`,
  carrot: () => `<path d="M34 34Q50 20 66 38Q60 62 14 92Q8 92 10 86Q24 48 34 34Z" fill="#F08A2C"/>${line("M36 50L46 56M28 66L36 71M52 40L58 46", "#C5641A", 3)}${line("M54 30Q56 14 70 6M58 32Q72 22 86 20M60 36Q76 36 90 40", LEAF, 7)}`,
  cabbage: ([fill, detail]) => `<circle cx="50" cy="54" r="38" fill="${fill}"/>${line("M50 90Q46 52 54 20M50 74Q30 62 22 38M50 68Q70 58 78 36M49 52Q38 42 36 28M51 48Q62 40 65 28", detail, 3.5)}`,
  cauliflower: () => `<path d="M8 52Q20 96 50 94T92 52Q76 48 68 66H32Q24 48 8 52Z" fill="#6FA84F"/><g fill="#FBF3DC" stroke="#DCCBA0" stroke-width="2.5"><circle cx="28" cy="46" r="15"/><circle cx="72" cy="46" r="15"/><circle cx="38" cy="28" r="15"/><circle cx="62" cy="28" r="15"/><circle cx="50" cy="50" r="18"/></g>`,
  broccoli: () => `<path d="M40 56H60L58 92H42Z" fill="#A8C97A"/>${line("M44 66L28 52M56 66L72 52", "#A8C97A", 8)}<g fill="#3F8447"><circle cx="24" cy="44" r="15"/><circle cx="76" cy="44" r="15"/><circle cx="38" cy="26" r="16"/><circle cx="62" cy="26" r="16"/><circle cx="50" cy="42" r="17"/></g>${dots([[22, 40], [36, 22], [62, 24], [50, 40], [76, 42]], "#6DB06C", 3)}`,
  zucchini: () => `<path d="M10 78Q8 64 24 54L70 20Q84 14 88 26T80 44L34 82Q18 92 10 78Z" fill="#6A9E4C"/>${line("M24 68L72 32M32 76L80 38", "#A7CC82", 3)}<path d="M74 16L88 6L96 16L88 30Z" fill="#3F7A3F"/>`,
  eggplant: () => `<path d="M62 24C78 34 92 60 74 80C56 98 24 92 18 70C12 48 40 46 46 26Z" fill="#5B3274"/>${line("M28 62Q32 54 44 48", "#9A6DB5")}<path d="M42 34Q40 18 54 16L60 4L68 8L64 18Q76 22 70 38L60 32L54 42Z" fill="${LEAF}"/>`,
  pumpkin: () => `<g fill="#E8862E" stroke="#C5641A" stroke-width="3"><ellipse cx="26" cy="60" rx="20" ry="28"/><ellipse cx="74" cy="60" rx="20" ry="28"/><ellipse cx="50" cy="60" rx="20" ry="31"/></g>${line("M50 30Q48 18 58 10", LEAF, 8)}`,
  butternut: () => `<path d="M38 16H62Q64 40 74 52C92 74 72 95 50 95S8 74 26 52Q36 40 38 16Z" fill="#E9BE7C"/>${line("M30 72Q30 62 38 55", "#FBE3B6")}<path d="M36 18L42 4H56L64 18Q50 24 36 18Z" fill="#8A7A3E"/>`,
  garlic: () => `<path d="M50 10Q50 30 64 38C86 48 90 66 80 78Q72 88 50 86T20 78C10 66 14 48 36 38Q50 30 50 10Z" fill="#F7EEDC" stroke="#CDBB98" stroke-width="3"/>${line("M50 34Q32 56 40 84M50 34Q68 56 60 84", "#C9A7B8", 3)}`,
  beet: () => `<path d="M50 38C74 34 86 48 82 64S62 86 54 90L50 99L46 90C38 86 22 80 18 64S26 34 50 38Z" fill="#8E2A55"/>${line("M30 58Q32 50 40 47", "#C9668F")}${line("M50 38Q48 20 32 8M50 38V6M50 38Q52 20 68 8", "#B23A68", 4)}<g fill="${LEAF}"><ellipse cx="30" cy="12" rx="8" ry="12" transform="rotate(-36 30 12)"/><ellipse cx="50" cy="12" rx="8" ry="12"/><ellipse cx="70" cy="12" rx="8" ry="12" transform="rotate(36 70 12)"/></g>`,
  corn: () => `<path d="M50 6C68 14 70 60 60 86H40C30 60 32 14 50 6Z" fill="#F3C63F"/>${dots([[44, 24], [56, 24], [42, 36], [50, 36], [58, 36], [42, 48], [50, 48], [58, 48], [44, 60], [56, 60]], "#D79F1E", 2.8)}<path d="M50 96Q14 80 24 36Q42 52 50 96Z" fill="#6FA84F"/><path d="M50 96Q86 80 76 36Q58 52 50 96Z" fill="${LEAF}"/>`,
  mushroom: () => `<path d="M38 52H62Q58 74 66 90H34Q42 74 38 52Z" fill="#F4E9D3"/><path d="M8 54C8 26 30 12 50 12S92 26 92 54Q50 66 8 54Z" fill="#C89B6A"/>${line("M24 40Q28 28 40 24", "#EACBA3")}`,
  apple: ([fill, shine]) => `<path d="M50 32C68 18 92 30 90 56C88 80 70 96 58 92Q50 88 42 92C30 96 12 80 10 56C8 30 32 18 50 32Z" fill="${fill}"/>${line("M22 54Q22 42 32 38", shine)}<path d="M52 20Q60 4 80 8Q74 26 52 20Z" fill="${LEAF}"/>${line("M50 34Q48 22 44 14", STEM)}`,
  pear: ([fill, shine]) => `<path d="M50 18C66 18 64 38 72 50C88 70 74 94 50 94S12 70 28 50C36 38 34 18 50 18Z" fill="${fill}"/>${line("M30 66Q30 58 36 52", shine)}${line("M50 20Q50 10 56 6", STEM)}`,
  banana: () => `<path d="M20 12L30 10Q34 52 90 68Q94 74 90 78Q34 96 18 44Q14 26 20 12Z" fill="#F5CC45"/>${line("M27 26Q34 66 82 74", "#D4A21F", 3)}<path d="M19 6L30 4L31 14L20 16ZM86 66L95 70L92 80L85 79Z" fill="#7A5B3C"/>`,
  grapes: ([fill, shine]) => `${line("M50 26V8", STEM)}<path d="M52 20Q64 2 86 14Q78 32 52 20Z" fill="${LEAF}"/>${dots([[26, 36], [50, 34], [74, 36], [38, 52], [62, 52], [50, 68], [32, 66], [68, 66], [50, 86]], fill, 13)}${dots([[22, 32], [46, 30], [70, 32], [34, 48], [58, 48], [46, 64], [46, 82]], shine, 3)}`,
  orange: ([fill, shine]) => round(fill, shine) + leafTop + dots([[56, 66], [66, 54], [48, 78], [68, 72], [40, 62]], shine, 1.8),
  lemon: () => `<path d="M8 60Q14 56 18 46C28 24 62 18 80 34Q86 36 94 34Q90 42 88 48C84 78 44 92 24 74Q16 68 8 60Z" fill="#F6D84A"/>${line("M30 50Q36 40 48 36", "#FFF2A8")}<path d="M82 32Q80 12 60 8Q58 28 82 32Z" fill="${LEAF}"/>`,
  lime: () => round("#7DB547", "#C4E08F") + leafTop,
  peach: ([fill, shine]) => round(fill, shine) + line("M54 20Q40 50 56 92", "#D9643E", 3) + leafTop,
  plum: ([fill, crease, shine]) => `<ellipse cx="50" cy="58" rx="33" ry="36" fill="${fill}"/>${line("M54 24Q42 54 54 92", crease, 3)}${line("M27 54Q28 42 36 36", shine)}${leafTop}`,
  cherry: () => `${line("M30 66Q36 30 64 10Q68 38 70 62", LEAF, 4)}<path d="M64 12Q80 2 94 14Q82 28 64 12Z" fill="${LEAF}"/><g fill="#B3213B"><circle cx="30" cy="72" r="20"/><circle cx="70" cy="70" r="20"/></g>${line("M20 70Q21 62 27 60M60 68Q61 60 67 58", "#EE8093", 4)}`,
  mango: () => `<path d="M22 38C36 12 76 14 88 42S74 92 46 88S8 62 22 38Z" fill="#F2A33A"/><path d="M60 21C80 24 94 46 86 64C78 44 72 34 60 21Z" fill="#E4603B"/>${line("M28 52Q32 40 42 34", "#FFD98C")}${line("M42 22Q38 12 42 6", STEM)}`,
  avocado: () => `<path d="M50 8C66 8 66 30 74 46C90 72 74 94 50 94S10 72 26 46C34 30 34 8 50 8Z" fill="#3E6B3A"/><path d="M50 16C61 16 60 34 67 49C80 70 68 86 50 86S20 70 33 49C40 34 39 16 50 16Z" fill="#DDE59A"/><circle cx="50" cy="64" r="14" fill="#8A5A34"/>${line("M43 61Q44 56 49 55", "#C79463", 3)}`,
  pomegranate: () => `<path d="M38 24L34 6L44 14L50 4L56 14L66 6L62 24Z" fill="#B3263A"/><circle cx="50" cy="58" r="36" fill="#CF3347"/><path d="M50 36C70 36 78 50 74 64S58 82 50 82S28 78 26 64S30 36 50 36Z" fill="#F7DFC4"/>${dots([[40, 48], [52, 46], [62, 52], [36, 60], [48, 59], [60, 65], [42, 71], [54, 74]], "#B3263A", 5)}`,
  persimmon: () => `<ellipse cx="50" cy="60" rx="40" ry="32" fill="#EE7F2B"/>${line("M20 58Q22 48 30 44", "#FFC08A")}<path d="M50 34L28 26L44 24L50 12L56 24L72 26Z" fill="${LEAF}"/>`,
  strawberry: () => `<path d="M50 28C74 18 92 32 86 52C80 74 62 92 50 95C38 92 20 74 14 52C8 32 26 18 50 28Z" fill="#E23A48"/>${dots([[34, 46], [50, 44], [66, 46], [28, 58], [42, 60], [58, 60], [72, 58], [40, 74], [56, 76]], "#FBD98A", 2.6)}<path d="M50 32L26 34L38 24L32 12L48 18L52 6L58 18L72 12L64 24L76 34Z" fill="${LEAF}"/>`,
  kiwi: () => `<ellipse cx="50" cy="52" rx="42" ry="38" fill="#8A6A3C"/><ellipse cx="50" cy="52" rx="36" ry="32" fill="#8FC04C"/><ellipse cx="50" cy="52" rx="12" ry="9" fill="#EFF3CF"/>${dots([[50, 34], [64, 39], [71, 52], [64, 65], [50, 70], [36, 65], [29, 52], [36, 39]], "#2F2A1C", 2.6)}`,
  pineapple: () => `<path d="M50 40L30 26L40 26L34 8L48 20L50 2L54 20L68 8L60 26L72 26Z" fill="${LEAF}"/><ellipse cx="50" cy="66" rx="26" ry="31" fill="#EBB13A"/>${line("M32 48L70 82M26 62L58 95M44 37L75 66M68 48L30 82M74 62L42 95M56 37L25 66", "#BF7F1E", 3)}`,
  watermelon: () => `<path d="M4 34H96A46 48 0 0 1 4 34Z" fill="#2F7A4B"/><path d="M11 34H89A39 41 0 0 1 11 34Z" fill="#E6F2C8"/><path d="M16 34H84A34 36 0 0 1 16 34Z" fill="#EF4F5B"/>${dots([[34, 43], [50, 45], [66, 43], [42, 57], [58, 57]], "#3A2028", 2.8)}`,
  melon: () => `<ellipse cx="50" cy="56" rx="40" ry="35" fill="#E9C765"/>${line("M50 21V91M34 24Q18 56 34 88M66 24Q82 56 66 88", "#FBF0C4", 3.5)}${line("M50 22Q50 12 60 10", LEAF, 6)}`,
  dates: () => `<g fill="#7B4022"><ellipse cx="30" cy="50" rx="17" ry="28" transform="rotate(-24 30 50)"/><ellipse cx="70" cy="50" rx="17" ry="28" transform="rotate(24 70 50)"/></g><ellipse cx="50" cy="58" rx="18" ry="31" fill="#96532E"/>${line("M44 40Q40 56 45 74M55 38Q52 54 56 66", "#C98B5E", 3)}${line("M50 28V14", STEM)}`,
};

const RED = ["#E94331", "#FF9180"];
const YELLOW = ["#F2C230", "#FFF0B0"];
const GREEN = ["#5FA04E", "#A9D497"];
const has = (...words) => (text) => words.some((word) => text.includes(word));
const isRed = (text) => /אדומ|אדום|סגול|(^| )רד( |$)/.test(text);
const isYellow = has("צהוב", "זהוב", "מוזהב", "זהב");
const isHot = has("חריף", "שיפקה", "שאטה", "שטה", "חלפינו");
const isGreen = has("ירוק", "סמיט", "סמ", "בהיר");

// First word of the name (any of these) -> the drawing and its colours.
const PRODUCE = [
  [["עגבניה", "עגבניות", "עגבנייה", "עגבנית"], (t) => [t.includes("שרי") ? "cherryTomato" : "tomato", isYellow(t) ? YELLOW : isGreen(t) ? GREEN : RED]],
  [["מלפפון", "מלפפונים"], () => ["cucumber"]],
  [["פלפל", "גמבה"], (t) => [isHot(t) ? "hotPepper" : "pepper", isYellow(t) ? YELLOW : t.includes("כתום") ? ["#EE8A2C", "#FFC68A"] : isGreen(t) || (isHot(t) && !isRed(t)) ? GREEN : RED]],
  [["בצל", "בצלים"], (t) => ["onion", isRed(t) ? ["#9B3B66", "#D191AF"] : ["#DDA24C", "#B0752A"]]],
  [["תפוא", "תפוחאדמה"], (t) => ["potato", isRed(t) ? ["#BF5A4B", "#8A3A30"] : ["#D9B26F", "#A67C3D"]]],
  [["בטטה", "בטטות"], () => ["sweetPotato"]],
  [["גזר"], () => ["carrot"]],
  [["כרוב"], (t) => ["cabbage", isRed(t) ? ["#84407A", "#C48ABB"] : ["#A9CC7C", "#EAF3CF"]]],
  [["כרובית"], () => ["cauliflower"]],
  [["ברוקולי"], () => ["broccoli"]],
  [["קישוא", "קישואים", "זוקיני"], () => ["zucchini"]],
  [["חציל", "חצילים"], () => ["eggplant"]],
  [["דלעת"], () => ["pumpkin"]],
  [["דלורית"], () => ["butternut"]],
  [["שום"], () => ["garlic"]],
  [["סלק"], () => ["beet"]],
  [["תירס"], () => ["corn"]],
  [["פטריות", "פטריה", "פטריית", "שמפיניון"], () => ["mushroom"]],
  [["תפוח", "תפוחי", "תפוחים", "תפוע"], (t) => ["apple", isYellow(t) ? ["#EBC94A", "#FFF3B8"] : isGreen(t) ? ["#8DBF4A", "#D3E9A4"] : ["#D93A3A", "#FF9A92"]]],
  [["אגס", "אגסים"], (t) => ["pear", isRed(t) ? ["#B5423C", "#E99088"] : ["#BFCB55", "#EDF2B4"]]],
  [["בננה", "בננות"], () => ["banana"]],
  [["ענבים", "ענב"], (t) => ["grapes", isRed(t) ? ["#A23350", "#E08DA3"] : t.includes("שחור") ? ["#46305E", "#9A83B5"] : ["#A5C355", "#E3EFB6"]]],
  [["תפוז", "תפוזים"], () => ["orange", ["#F39325", "#FFC97F"]]],
  [["קלמנטינה", "קלמנטינות", "מנדרינה"], () => ["orange", ["#EF7A1F", "#FFB673"]]],
  [["אשכולית", "אשכוליות"], (t) => ["orange", isRed(t) ? ["#EE8160", "#FFC2AC"] : ["#F3CF57", "#FFF0B0"]]],
  [["פומלה", "פומלית"], () => ["orange", ["#C9D565", "#EFF4B8"]]],
  [["לימון", "לימונים"], (t) => [has("ליים", "פרסי")(t) ? "lime" : "lemon"]],
  [["ליים"], () => ["lime"]],
  [["אפרסק", "אפרסקים"], () => ["peach", ["#F4A05A", "#FFD6A8"]]],
  [["נקטרינה", "נקטרינות"], () => ["peach", ["#E5613E", "#FFB59A"]]],
  [["משמש", "משמשים"], () => ["peach", ["#F2AA3E", "#FFDFA0"]]],
  [["שזיף", "שזיפים"], (t) => ["plum", isYellow(t) ? ["#EDBE45", "#C08C1E", "#FFF0B0"] : isGreen(t) ? ["#A3BF4F", "#748F2C", "#E0EDAE"] : ["#7A2A52", "#521838", "#C07FA4"]]],
  [["דובדבן", "דובדבנים"], () => ["cherry"]],
  [["מנגו"], () => ["mango"]],
  [["אבוקדו"], () => ["avocado"]],
  [["רימון", "רימונים"], () => ["pomegranate"]],
  [["אפרסמון", "אפרסמונים"], () => ["persimmon"]],
  [["תות", "תותים"], () => ["strawberry"]],
  [["קיווי"], () => ["kiwi"]],
  [["אננס"], () => ["pineapple"]],
  [["אבטיח", "אבטיחים"], () => ["watermelon"]],
  [["מלון", "מלונים"], () => ["melon"]],
  [["תמר", "תמרים"], () => ["dates"]],
];
const BY_WORD = new Map(PRODUCE.flatMap(([words, pick]) => words.map((word) => [word, pick])));
const PACKING = new Set(["מארז", "ארגז", "מיני", "בייבי", "מגש", "שק", "רשת", "סלסלת"]);
const COLOUR = /^(אדומ|אדום|ירוק|צהוב|כתום|כתומ|סגול|לבן|שחור)/;
const LOOSE = has("תפזורת", "שקיל", "במשקל", "לפי משקל", "ארוז");
// Dried, fried, pickled, ground… is another product, and so is a leek ("spring onion") or black pepper.
const PROCESSED = new RegExp("(^| )[בה]?(רסק|סלט|ציר|פירה|צילי|אבקה|אבקת|קוביות|פלחים|ירקות) |ציפס|מטוגן|מטוגנ|סוכר|מיובש|חמוצ|חמוץ|במלח"
  + "|כבוש|קלוי|פופקורן|מיונז|בגריל|צלוי|גבישי|פרוס|מבושל|מתובל|ממולא|קפוא|מרוסק|חתוכ|בטעמ|בטעם|שחוק|טחון|גרוס|אנגלי|טבעי|טיבעי|פיצוחים"
  + "|מגולען|גלעין|ללא גרעין|מעדן|בונבון|שוקולד|מצופה|פריך|רוטב|ממרח|ריבת|שימור");
const NOT_THIS = { פלפל: /שחור|לבן|יבש|שלם/, בצל: /ירוק/, שום: /ירוק/, כרוב: /סיני/, סלק: /עלים/, תפוח: /עץ יבש/ };

/** SVG content (100 x 100) for a loose fruit or vegetable, or null when it is anything else. */
export function produceArt(product) {
  const text = (product.item_name ?? "").replace(/["'`׳״.]/g, "").replace(/תפוחי? אדמה/, "תפוחאדמה").replace(/[(),*/-]/g, " ").trim();
  const words = text.split(/\s+/);
  if (PACKING.has(words[0])) words.shift();
  const pick = BY_WORD.get(words[0]);
  const loose = product.per_kilogram || (!product.size && (LOOSE(text) || words.slice(1).every((word) => COLOUR.test(word))));
  if (!pick || !loose || PROCESSED.test(`${text} `) || NOT_THIS[words[0]]?.test(text)) return null;
  const [name, colours] = pick(text);
  return { name, svg: ART[name](colours) };
}

export const drawingNames = Object.keys(ART);
