// Localized SEO landing pages: es, zh, ja, ko, UK, Canada, USA, de, fr, it, nl.
export const SITE = "https://roxtaxi.com";

export const CLUSTERS = {
  home: { en: "/", es: "/es", "zh-Hans": "/zh", ja: "/ja", ko: "/ko", "en-GB": "/uk", "en-CA": "/ca" },
  taxi: { en: "/taxi", es: "/es/taxi", "en-GB": "/uk/taxi", "en-CA": "/ca/taxi" },
  tours: { en: "/tours", es: "/es/tours" },
};

export const alternatesFor = (cluster) =>
  [...Object.entries(CLUSTERS[cluster]).map(([hreflang, path]) => ({ hreflang, href: SITE + path })),
    { hreflang: "x-default", href: SITE + (CLUSTERS[cluster].en || (cluster.startsWith("tour:") ? "/tours" : "/taxi")) }];

const card = (title, body, to) => ({ title, body, to });

const ES = {
  "": {
    title: "Taxi en Nasáu, Bahamas | Traslados al aeropuerto LPIA, Atlantis y excursiones",
    description: "Taxi en Nasáu (Bahamas) con conductores con licencia 24/7: traslados desde el aeropuerto LPIA desde $35, Atlantis, Paradise Island, Baha Mar, Cable Beach y puerto de cruceros. Excursiones y alquiler de coches. Reserva online en español.",
    keywords: "taxi Nasáu, taxi Nassau Bahamas, traslado aeropuerto Nassau, taxi aeropuerto LPIA, taxi Atlantis Paradise Island, excursiones Nassau, tours Bahamas, alquiler de coche Nassau, puerto de cruceros Nassau taxi, viaje a Bahamas desde España",
    eyebrow: "Nasáu · Bahamas",
    h1: "Tu taxi de confianza en Nasáu, Bahamas",
    intro: "Conductores locales con licencia, tarifas fijas y seguimiento GPS en vivo. Te esperamos en el aeropuerto LPIA, en tu hotel o en el puerto de cruceros, de día o de noche.",
    cta: "Reservar un taxi", cta2: "Ver excursiones",
    cards: [
      card("Traslados al aeropuerto", "Desde el aeropuerto LPIA desde $35 a Cable Beach, Baha Mar, Atlantis y el centro. Seguimos tu vuelo si llega con retraso.", "/taxi"),
      card("Excursiones y tours", "Nado con delfines, Blue Lagoon, Atlantis, playas e historia de Nasáu con guías locales.", "/tours"),
      card("Alquiler de coches", "Coches entregados en el aeropuerto o en tu hotel. Recuerda: en Bahamas se conduce por la izquierda.", "/rentals"),
    ],
    stepsTitle: "Cómo reservar",
    steps: ["Elige origen y destino: el precio aparece al instante.", "Añade pasajeros, maletas o silla infantil.", "Paga online con tarjeta o PayPal y recibe la confirmación por correo."],
    note: "Precios en dólares (USD). El dólar bahameño equivale 1:1 al dólar estadounidense. Las tarjetas europeas funcionan normalmente; tu banco hace la conversión desde euros.",
    faq: [
      { q: "¿Cuánto cuesta un taxi del aeropuerto de Nasáu al hotel?", a: "Los traslados desde el aeropuerto LPIA empiezan en $35 para dos personas. El precio exacto aparece al elegir tu destino al reservar." },
      { q: "¿Habláis español?", a: "La reserva online está disponible en español y puedes escribirnos por WhatsApp a cualquier hora." },
      { q: "¿Puedo pagar con tarjeta?", a: "Sí, puedes pagar online con tarjeta de crédito o débito, o con PayPal." },
    ],
  },
  taxi: {
    title: "Taxi aeropuerto Nassau (LPIA) | Tarifas fijas a Atlantis, Baha Mar y Cable Beach",
    description: "Reserva tu taxi en Nasáu: aeropuerto LPIA, Atlantis, Paradise Island, Baha Mar, Cable Beach, centro y puerto de cruceros. Tarifas fijas, conductores con licencia 24/7, silla infantil disponible.",
    keywords: "taxi aeropuerto Nassau, tarifa taxi Nassau Atlantis, taxi LPIA, taxi Baha Mar, taxi Cable Beach, taxi puerto cruceros Nassau, taxi 24 horas Nassau",
    eyebrow: "Taxi · Nasáu",
    h1: "Taxi en Nasáu con tarifas fijas",
    intro: "Ves el precio antes de reservar. Rutas habituales entre el aeropuerto, los hoteles de Cable Beach y Paradise Island, el centro y el puerto de cruceros, y trayectos con varias paradas.",
    cta: "Ver tarifas y reservar", cta2: "Pedir presupuesto",
    cta2To: "/quote",
    cards: [
      card("Aeropuerto LPIA", "Recogida a la salida con seguimiento de tu vuelo. Desde $35.", "/taxi"),
      card("Puerto de cruceros", "Recogida en Prince George Wharf para playas, Atlantis o excursiones.", "/taxi"),
      card("Varias paradas", "Añade tantas paradas como quieras; cada tramo se cobra con su tarifa.", "/taxi"),
    ],
    stepsTitle: "Reserva en 1 minuto",
    steps: ["Elige origen y destino.", "Indica fecha, hora y número de pasajeros.", "Paga online y recibe tu confirmación con seguimiento en vivo."],
    note: "Primeros dos pasajeros incluidos; cada pasajero adicional tiene un pequeño suplemento. Silla infantil disponible por $2.",
    faq: [
      { q: "¿El precio es fijo?", a: "Sí. Las rutas publicadas tienen tarifa fija, sin taxímetro ni sorpresas." },
      { q: "¿Y si mi vuelo se retrasa?", a: "Seguimos tu vuelo y el conductor se adapta a la hora real de llegada." },
    ],
  },
  tours: {
    title: "Excursiones en Nasáu, Bahamas | Delfines, Blue Lagoon y Atlantis",
    description: "Excursiones en Nasáu con guías locales: nado con delfines, Blue Lagoon Island, Atlantis, Baha Mar, playas y tours para cruceristas. Reserva online en español.",
    keywords: "excursiones Nassau, tours Nassau Bahamas, nadar con delfines Nassau, Blue Lagoon Bahamas, excursión Atlantis, excursiones crucero Nassau",
    eyebrow: "Excursiones · Bahamas",
    h1: "Excursiones en Nasáu para todos",
    intro: "Días de playa, delfines, historia y comida local. Ideales si llegas en crucero y quieres volver a tiempo al barco.",
    cta: "Ver todas las excursiones", ctaTo: "/tours", cta2: "Reservar un taxi", cta2To: "/taxi",
    cards: [
      card("Nado con delfines", "Experiencia estrella en Blue Lagoon Island.", "/tours/blue-lagoon"),
      card("Atlantis", "Visita el resort más famoso de Paradise Island.", "/tours/atlantis"),
      card("Cable Beach", "Un día de playa con traslado incluido.", "/tours/cable-beach-day"),
    ],
    stepsTitle: "Cómo funciona",
    steps: ["Elige la excursión y la fecha.", "Indica cuántas personas vienen.", "Paga online y recibe los detalles de recogida."],
    note: "Precios en dólares (USD). Recogida en hoteles y en el puerto de cruceros.",
    faq: [
      { q: "¿Sirven para pasajeros de crucero?", a: "Sí, los horarios se ajustan a tu escala y te devolvemos al puerto a tiempo." },
    ],
  },
};

const ZH = {
  "": {
    title: "巴哈马拿骚出租车 | 林登·平德林机场 (LPIA) 接送、亚特兰蒂斯与旅游行程",
    description: "巴哈马拿骚持牌出租车 24 小时服务：LPIA 机场接送 $35 起，前往亚特兰蒂斯、天堂岛、Baha Mar、Cable Beach 及邮轮码头。另有一日游与租车，可在线预订。",
    keywords: "拿骚出租车, 巴哈马出租车, 拿骚机场接送, LPIA 机场, 亚特兰蒂斯酒店接送, 天堂岛, 巴哈马旅游, 拿骚一日游, 与海豚共游, 巴哈马邮轮岸上游",
    eyebrow: "拿骚 · 巴哈马",
    h1: "拿骚可靠的出租车与旅游服务",
    intro: "本地持牌司机、固定价格、实时 GPS 追踪。无论在 LPIA 机场、酒店还是邮轮码头，日夜都可接送。",
    cta: "预订出租车", cta2: "查看旅游行程",
    cards: [
      card("机场接送", "LPIA 机场至 Cable Beach、Baha Mar、亚特兰蒂斯及市中心，$35 起。航班延误我们会跟踪。", "/taxi"),
      card("一日游与观光", "与海豚共游、蓝湖岛、亚特兰蒂斯、海滩与拿骚历史游。", "/tours"),
      card("租车服务", "可送车至机场或酒店。请注意：巴哈马靠左行驶。", "/rentals"),
    ],
    stepsTitle: "如何预订",
    steps: ["选择出发地和目的地，即时显示价格。", "添加乘客人数、行李或儿童安全座椅。", "使用银行卡或 PayPal 在线支付，邮件确认。"],
    note: "价格以美元 (USD) 计。巴哈马元与美元 1:1 等值。来自亚洲的旅客通常经美国城市（如迈阿密）转机抵达拿骚。",
    faq: [
      { q: "从拿骚机场到酒店需要多少钱？", a: "LPIA 机场接送两人 $35 起，预订时选择目的地即可看到准确价格。" },
      { q: "可以在线付款吗？", a: "可以，支持信用卡、借记卡和 PayPal 在线支付。" },
    ],
  },
};

const JA = {
  "": {
    title: "バハマ・ナッソーのタクシー | LPIA空港送迎・アトランティス・観光ツアー",
    description: "バハマ・ナッソーの公認タクシー（24時間）。LPIA空港送迎は$35から。アトランティス、パラダイス島、バハマー、ケーブルビーチ、クルーズ港へ。ツアーやレンタカーもオンライン予約可能。",
    keywords: "ナッソー タクシー, バハマ タクシー, ナッソー 空港送迎, LPIA 空港, アトランティス 送迎, パラダイス島, バハマ 観光, ナッソー ツアー, イルカと泳ぐ バハマ, クルーズ 寄港地観光 ナッソー",
    eyebrow: "ナッソー · バハマ",
    h1: "ナッソーで安心のタクシーと観光",
    intro: "地元の公認ドライバー、明朗な定額料金、リアルタイムGPS追跡。LPIA空港、ホテル、クルーズ港へ昼夜問わずお迎えします。",
    cta: "タクシーを予約", cta2: "ツアーを見る",
    cards: [
      card("空港送迎", "LPIA空港からケーブルビーチ、バハマー、アトランティス、ダウンタウンへ$35から。フライト遅延にも対応。", "/taxi"),
      card("ツアー・観光", "イルカと泳ぐ体験、ブルーラグーン島、アトランティス、ビーチやナッソーの歴史散策。", "/tours"),
      card("レンタカー", "空港やホテルへ配車。バハマは左側通行です。", "/rentals"),
    ],
    stepsTitle: "予約方法",
    steps: ["出発地と目的地を選ぶと料金がすぐに表示されます。", "人数、荷物、チャイルドシートを追加。", "カードまたはPayPalでオンライン決済、メールで確認。"],
    note: "料金は米ドル（USD）表示です。バハマ・ドルは米ドルと1:1の等価です。日本からは米国の都市（マイアミなど）経由での到着が一般的です。",
    faq: [
      { q: "ナッソー空港からホテルまでいくらですか？", a: "LPIA空港送迎は2名で$35から。予約時に目的地を選ぶと正確な料金が表示されます。" },
      { q: "オンラインで支払えますか？", a: "はい。クレジットカード、デビットカード、PayPalでお支払いいただけます。" },
    ],
  },
};

const KO = {
  "": {
    title: "바하마 나소 택시 | LPIA 공항 픽업·아틀란티스·투어",
    description: "바하마 나소 공인 택시 24시간 운영: LPIA 공항 픽업 $35부터, 아틀란티스, 파라다이스 아일랜드, 바하 마르, 케이블 비치, 크루즈 항구까지. 투어와 렌터카도 온라인 예약.",
    keywords: "나소 택시, 바하마 택시, 나소 공항 픽업, LPIA 공항, 아틀란티스 리조트 이동, 파라다이스 아일랜드, 바하마 여행, 나소 투어, 돌고래와 수영 바하마, 크루즈 기항지 투어 나소",
    eyebrow: "나소 · 바하마",
    h1: "나소에서 믿을 수 있는 택시와 투어",
    intro: "현지 공인 기사, 고정 요금, 실시간 GPS 추적. LPIA 공항, 호텔, 크루즈 항구 어디서든 밤낮으로 모십니다.",
    cta: "택시 예약하기", cta2: "투어 보기",
    cards: [
      card("공항 픽업", "LPIA 공항에서 케이블 비치, 바하 마르, 아틀란티스, 다운타운까지 $35부터. 항공편 지연도 추적합니다.", "/taxi"),
      card("투어·관광", "돌고래와 수영, 블루 라군 섬, 아틀란티스, 해변과 나소 역사 투어.", "/tours"),
      card("렌터카", "공항이나 호텔로 차량을 배달합니다. 바하마는 좌측 통행입니다.", "/rentals"),
    ],
    stepsTitle: "예약 방법",
    steps: ["출발지와 목적지를 고르면 요금이 바로 표시됩니다.", "인원, 짐, 유아용 카시트를 추가하세요.", "카드 또는 PayPal로 온라인 결제 후 이메일로 확인받으세요."],
    note: "요금은 미국 달러(USD) 기준입니다. 바하마 달러는 미국 달러와 1:1입니다. 한국에서는 보통 미국 도시(마이애미 등)를 경유해 도착합니다.",
    faq: [
      { q: "나소 공항에서 호텔까지 요금은 얼마인가요?", a: "LPIA 공항 픽업은 2인 기준 $35부터이며, 예약 시 목적지를 선택하면 정확한 요금이 표시됩니다." },
      { q: "온라인 결제가 되나요?", a: "네. 신용카드, 체크카드, PayPal로 결제할 수 있습니다." },
    ],
  },
};

const enCards = (word) => [
  card("Airport transfers", "LPIA airport to Cable Beach, Baha Mar, Atlantis and downtown from $35. We track your flight if it lands late.", "/taxi"),
  card("Tours & excursions", "Dolphin swims, Blue Lagoon Island, Atlantis, beaches and Nassau history with local guides.", "/tours"),
  card(`Car hire`, `Cars delivered to the airport or your hotel. Good news for ${word} drivers: the Bahamas drives on the left.`, "/rentals"),
];

const UK = {
  "": {
    title: "Nassau Taxi Bahamas for UK Travellers | LPIA Airport Transfers & Holiday Tours",
    description: "Nassau taxi service for UK holidaymakers: LPIA airport transfers from $35 to Atlantis, Paradise Island, Baha Mar and Cable Beach, plus Bahamas tours and car hire. Licensed 24/7 drivers, fixed fares, book online with a UK card.",
    keywords: "Nassau taxi UK, Bahamas holiday transfers, Nassau airport transfer from London, LPIA taxi, Atlantis transfer, Bahamas holidays UK, Nassau excursions, Bahamas car hire, Nassau cruise excursions",
    eyebrow: "Nassau · Bahamas · for UK guests",
    h1: "Your Nassau taxi, sorted before you fly",
    intro: "Landing on the London Heathrow flight? Your licensed driver meets you at LPIA, with fixed fares, live GPS tracking and help with your luggage.",
    cta: "Book a taxi", cta2: "See excursions",
    cards: enCards("UK"),
    stepsTitle: "How booking works",
    steps: ["Pick your pickup and drop-off and see the fare instantly.", "Add passengers, suitcases or a child seat.", "Pay online with your UK card or PayPal and get your confirmation by email."],
    note: "Prices are in US dollars. The Bahamian dollar is pegged 1:1 to the US dollar. UK debit and credit cards work as normal, and your bank converts from pounds.",
    faq: [
      { q: "How much is a taxi from Nassau airport to my hotel?", a: "LPIA airport transfers start at $35 for two people. You'll see the exact fare when you choose your destination." },
      { q: "Can I pay with a UK card?", a: "Yes, Visa and Mastercard from UK banks work, and so does PayPal." },
    ],
  },
  taxi: {
    title: "Nassau Airport Taxi (LPIA) for UK Travellers | Fixed Fares to Atlantis & Cable Beach",
    description: "Pre-book your Nassau airport taxi from the UK: fixed fares from LPIA to Atlantis, Paradise Island, Baha Mar, Cable Beach and downtown. Licensed drivers, flight tracking, child seats available.",
    keywords: "Nassau airport taxi UK, LPIA transfer, pre-book taxi Nassau, Atlantis airport transfer, Baha Mar transfer, Cable Beach taxi, Bahamas holiday taxi",
    eyebrow: "Taxi · Nassau",
    h1: "Fixed-fare Nassau taxis, pre-booked from the UK",
    intro: "See the fare before you book, with no meter and no haggling on arrival. Popular routes include the airport, Cable Beach and Paradise Island hotels, downtown and the cruise port.",
    cta: "See fares & book", cta2: "Get a quote", cta2To: "/quote",
    cards: [
      card("LPIA arrivals", "Meet-and-greet with flight tracking. From $35.", "/taxi"),
      card("Cruise port", "Pickups at Prince George Wharf for beaches, Atlantis or tours.", "/taxi"),
      card("Multi-stop trips", "Add as many stops as you like, and each leg is priced at its own fare.", "/taxi"),
    ],
    stepsTitle: "Book in a minute",
    steps: ["Choose pickup and drop-off.", "Set date, time and passengers.", "Pay online and get live tracking on the day."],
    note: "First two passengers included, with a small fee per extra guest. Child car seats are $2 each.",
    faq: [
      { q: "Are the fares fixed?", a: "Yes. Published routes have fixed fares, so there are no surprises." },
      { q: "What if my flight is delayed?", a: "We track your flight and your driver adjusts to the real landing time." },
    ],
  },
};

const CA = {
  "": {
    title: "Nassau Taxi Bahamas for Canadian Travellers | LPIA Airport Transfers & Tours",
    description: "Nassau taxi service for Canadians: LPIA airport transfers from $35 USD to Atlantis, Paradise Island, Baha Mar and Cable Beach, plus Bahamas tours and car rentals. Licensed 24/7 drivers, fixed fares, book online with a Canadian card.",
    keywords: "Nassau taxi Canada, Bahamas vacation transfers, Nassau airport transfer from Toronto, LPIA taxi, Atlantis transfer, Bahamas vacation Canada, Nassau excursions, Bahamas car rental, Nassau cruise excursions",
    eyebrow: "Nassau · Bahamas · for Canadian guests",
    h1: "Your Nassau ride, booked before you leave Canada",
    intro: "Flying in from Toronto? Your licensed driver meets you at LPIA, with fixed fares, live GPS tracking and help with your bags.",
    cta: "Book a taxi", cta2: "See excursions",
    cards: enCards("Canadian"),
    stepsTitle: "How booking works",
    steps: ["Pick your pickup and drop-off and see the fare instantly.", "Add passengers, suitcases or a child seat.", "Pay online with your Canadian card or PayPal and get your confirmation by email."],
    note: "Prices are in US dollars. Canadian credit and debit cards work as normal, and your bank converts from Canadian dollars.",
    faq: [
      { q: "How much is a taxi from Nassau airport to my resort?", a: "LPIA airport transfers start at $35 USD for two people. You'll see the exact fare when you choose your destination." },
      { q: "Can I pay with a Canadian card?", a: "Yes, Visa and Mastercard from Canadian banks work, and so does PayPal." },
    ],
  },
  taxi: {
    title: "Nassau Airport Taxi (LPIA) for Canadians | Fixed Fares to Atlantis & Cable Beach",
    description: "Pre-book your Nassau airport taxi from Canada: fixed fares in USD from LPIA to Atlantis, Paradise Island, Baha Mar, Cable Beach and downtown. Licensed drivers, flight tracking, child seats available.",
    keywords: "Nassau airport taxi Canada, LPIA transfer, pre-book taxi Nassau, Atlantis airport transfer, Baha Mar transfer, Cable Beach taxi, Bahamas vacation taxi",
    eyebrow: "Taxi · Nassau",
    h1: "Fixed-fare Nassau taxis, pre-booked from Canada",
    intro: "See the fare in USD before you book. Popular routes include the airport, Cable Beach and Paradise Island resorts, downtown and the cruise port.",
    cta: "See fares & book", cta2: "Get a quote", cta2To: "/quote",
    cards: UK.taxi.cards,
    stepsTitle: "Book in a minute",
    steps: UK.taxi.steps,
    note: UK.taxi.note,
    faq: UK.taxi.faq,
  },
};

// Popular fixed-fare trips. `price` is the published fare used in static text; the page also shows the live fare.
const TRIPS = [
  { key: "airport-atlantis", serviceId: "airport-paradise", price: 45,
    slug: { es: "aeropuerto-atlantis", uk: "airport-to-atlantis", ca: "airport-to-atlantis" },
    from: { es: "el aeropuerto LPIA", en: "LPIA Airport" }, to: { es: "Atlantis / Paradise Island", en: "Atlantis / Paradise Island" } },
  { key: "cruise-port-atlantis", serviceId: "port-paradise", price: 20,
    slug: { es: "puerto-cruceros-atlantis", uk: "cruise-port-to-atlantis", ca: "cruise-port-to-atlantis" },
    from: { es: "el puerto de cruceros", en: "Nassau Cruise Port" }, to: { es: "Atlantis / Paradise Island", en: "Atlantis / Paradise Island" } },
  { key: "cruise-port-cable-beach", serviceId: "port-bahamar", price: 25,
    slug: { es: "puerto-cruceros-cable-beach", uk: "cruise-port-to-cable-beach", ca: "cruise-port-to-cable-beach" },
    from: { es: "el puerto de cruceros", en: "Nassau Cruise Port" }, to: { es: "Baha Mar / Cable Beach", en: "Baha Mar / Cable Beach" } },
  { key: "airport-baha-mar", serviceId: "airport-bahamar", price: 35,
    slug: { es: "aeropuerto-baha-mar", uk: "airport-to-baha-mar", ca: "airport-to-baha-mar" },
    from: { es: "el aeropuerto LPIA", en: "LPIA Airport" }, to: { es: "Baha Mar", en: "Baha Mar" } },
  { key: "airport-cable-beach", serviceId: "airport-cablebeach", price: 35,
    slug: { es: "aeropuerto-cable-beach", uk: "airport-to-cable-beach", ca: "airport-to-cable-beach" },
    from: { es: "el aeropuerto LPIA", en: "LPIA Airport" }, to: { es: "Cable Beach", en: "Cable Beach" } },
];

const tripPath = (lk, t) => `/${lk}/taxi/${t.slug[lk]}`;
const isPort = (t) => t.key.startsWith("cruise");
const de = (f) => (f.startsWith("el ") ? `del ${f.slice(3)}` : `de ${f}`);

function tripPageEs(t) {
  const f = t.from.es, d = t.to.es;
  const cap = f.charAt(0).toUpperCase() + f.slice(1);
  return {
    title: `Taxi ${de(f)} a ${d} | $${t.price} tarifa fija · Nasáu`,
    description: `Taxi ${de(f)} a ${d} en Nasáu, Bahamas: $${t.price} tarifa fija para dos personas, conductores con licencia 24/7, seguimiento GPS en vivo. Reserva online en español.`,
    keywords: `taxi ${f.replace("el ", "")} ${d}, precio taxi ${d} Nassau, traslado ${d}, taxi Nassau ${d}`,
    eyebrow: "Taxi · Nasáu", h1: `Taxi ${de(f)} a ${d}`,
    intro: `${cap} → ${d} por $${t.price} para los dos primeros pasajeros. Sin taxímetro: ves el precio antes de reservar.${isPort(t) ? " Ideal para cruceristas: te recogemos a la salida del puerto." : " Seguimos tu vuelo por si llega con retraso."}`,
    cta: `Reservar por $${t.price}`, ctaTo: `/taxi?book=${t.serviceId}`, cta2: "Otras rutas", cta2To: "/es/taxi",
    serviceId: t.serviceId, priceLabel: "Tarifa actual",
    cards: TRIPS.filter((x) => x !== t).slice(0, 3).map((x) => card(`${x.from.es.replace("el ", "").replace(/^./, (c) => c.toUpperCase())} → ${x.to.es}`, `Tarifa fija desde $${x.price}.`, tripPath("es", x))),
    stepsTitle: "Reserva en 1 minuto",
    steps: ["Pulsa reservar: la ruta ya está elegida.", "Indica fecha, hora, pasajeros y maletas.", "Paga online y recibe tu confirmación."],
    note: "Primeros dos pasajeros incluidos; cada pasajero adicional tiene un pequeño suplemento. Silla infantil por $2. Precios en USD.",
    faq: [
      { q: `¿Cuánto cuesta el taxi ${de(f)} a ${d}?`, a: `$${t.price} para dos personas, con tarifa fija.` },
      { q: "¿Puedo añadir paradas?", a: "Sí, puedes añadir paradas al reservar; cada tramo se cobra con su tarifa." },
    ],
  };
}

function tripPageEn(lk, t) {
  const who = { uk: "UK", ca: "Canadian", us: "US" }[lk];
  const mkt = { uk: "UK", ca: "Canada", us: "USA" }[lk];
  const f = t.from.en, d = t.to.en;
  return {
    title: `${f} to ${d} Taxi | $${t.price} Fixed Fare · Nassau (${mkt} guests)`,
    description: `Pre-book your taxi from ${f} to ${d} in Nassau, Bahamas: $${t.price} USD fixed fare for two, licensed 24/7 drivers, live GPS tracking. Pay online with a ${who} card.`,
    keywords: `${f} to ${d} taxi, ${d} taxi fare, Nassau ${d} transfer, ${f} ${d} price, Bahamas taxi ${mkt}`,
    eyebrow: "Taxi · Nassau", h1: `${f} to ${d} taxi`,
    intro: `${f} → ${d} for $${t.price} USD for the first two passengers. No meter: you see the fare before you book.${isPort(t) ? " Perfect for cruise days, as we meet you outside the terminal." : " We track your flight in case it lands late."}`,
    cta: `Book for $${t.price}`, ctaTo: `/taxi?book=${t.serviceId}`, cta2: "Other routes", cta2To: `/${lk}/taxi`,
    serviceId: t.serviceId, priceLabel: "Current fare",
    cards: TRIPS.filter((x) => x !== t).slice(0, 3).map((x) => card(`${x.from.en} → ${x.to.en}`, `Fixed fare from $${x.price}.`, tripPath(lk, x))),
    stepsTitle: "Book in a minute",
    steps: ["Tap book, and the route is already chosen.", "Set date, time, passengers and luggage.", "Pay online and get your confirmation by email."],
    note: `First two passengers included, with a small fee per extra guest. Child car seats are $2 each. Prices in USD, and ${who} cards work as normal.`,
    faq: [
      { q: `How much is a taxi from ${f} to ${d}?`, a: `$${t.price} USD for two people, fixed fare.` },
      { q: "Can I add stops?", a: "Yes, add stops when you book, and each leg is priced at its own fare." },
    ],
  };
}

TRIPS.forEach((t) => {
  CLUSTERS[`trip:${t.key}`] = { es: tripPath("es", t), "en-GB": tripPath("uk", t), "en-CA": tripPath("ca", t) };
  ES[`taxi/${t.slug.es}`] = { ...tripPageEs(t), cluster: `trip:${t.key}` };
  UK[`taxi/${t.slug.uk}`] = { ...tripPageEn("uk", t), cluster: `trip:${t.key}` };
  CA[`taxi/${t.slug.ca}`] = { ...tripPageEn("ca", t), cluster: `trip:${t.key}` };
});
const popular = (lk, t) => card(lk === "es" ? `${t.from.es.replace("el ", "").replace(/^./, (c) => c.toUpperCase())} → ${t.to.es}` : `${t.from.en} → ${t.to.en}`, `$${t.price}`, tripPath(lk, t));
ES.taxi.popular = TRIPS.map((t) => popular("es", t));

const ES_TOURS = [
  { key: "dolphin", slug: "nadar-con-delfines", id: "dolphin-swim-blue-lagoon", price: 270, en: null,
    name: "Nado con delfines en Blue Lagoon Island",
    title: "Nadar con delfines en Nasáu, Bahamas | Blue Lagoon Island",
    description: "Nada con delfines en Blue Lagoon Island, a un corto trayecto en barco desde Nasáu. Ferry, instructores y recogida en hotel o puerto de cruceros. Reserva online en español.",
    keywords: "nadar con delfines Nassau, delfines Bahamas, Blue Lagoon delfines, excursión delfines Nassau, nadar con delfines crucero Nassau",
    intro: "Una experiencia que no olvidarás: nadas junto a delfines en las aguas turquesa de Blue Lagoon Island, con instructores que te guían en todo momento.",
    points: ["Ferry a Blue Lagoon Island incluido", "Instructores y equipo de seguridad", "Recogida en hotel o puerto de cruceros"],
    faq: [{ q: "¿Hace falta saber nadar?", a: "Llevarás chaleco salvavidas y los instructores te acompañan, pero es necesario sentirse cómodo en el agua." },
      { q: "¿Sirve para pasajeros de crucero?", a: "Sí, los horarios se ajustan a tu escala y vuelves al puerto a tiempo." }] },
  { key: "blue-lagoon", slug: "blue-lagoon", id: "blue-lagoon", price: 104, en: "/tours/blue-lagoon",
    name: "Día de playa en Blue Lagoon Island",
    title: "Excursión a Blue Lagoon Island desde Nasáu | Día de playa en Bahamas",
    description: "Día de playa en Blue Lagoon Island: arena blanca, aguas turquesa y ferry desde Nasáu. Ideal para familias y cruceristas. Reserva online en español.",
    keywords: "Blue Lagoon Island excursión, Blue Lagoon Bahamas, isla Blue Lagoon Nassau, excursión playa Nassau, excursiones crucero Nassau",
    intro: "Escapa a una isla privada a pocos minutos de Nasáu: playas tranquilas, agua cristalina y tiempo para relajarte.",
    points: ["Ferry ida y vuelta desde Nasáu", "Playa de arena blanca y aguas tranquilas", "Perfecto para familias y cruceristas"],
    faq: [{ q: "¿Cuánto dura la excursión?", a: "Es una excursión de día completo; al reservar ves el horario exacto." }] },
  { key: "atlantis", slug: "atlantis", id: "atlantis-tour", price: 60, en: "/tours/atlantis",
    name: "Tour de Paradise Island y Atlantis",
    title: "Tour de Atlantis y Paradise Island | Excursión desde Nasáu",
    description: "Tour guiado por Paradise Island y el resort Atlantis: acuario, marina y las mejores vistas. También pase de día a Aquaventure. Reserva online en español.",
    keywords: "tour Atlantis Bahamas, excursión Atlantis Nassau, Paradise Island tour, Aquaventure pase de día, visitar Atlantis crucero",
    intro: "Descubre el resort más famoso de las Bahamas y Paradise Island con un guía local. ¿Quieres más? Añade el pase de día al parque acuático Aquaventure.",
    points: ["Guía local por Paradise Island", "Atlantis, marina y acuario", "Visita completa con recogida incluida"],
    faq: [{ q: "¿Puedo entrar al parque acuático?", a: "Sí, elige el pase de día Atlantis Aquaventure al reservar." }] },
];
const esTourPath = (t) => `/es/tours/${t.slug}`;
ES_TOURS.forEach((t) => {
  CLUSTERS[`tour:${t.key}`] = t.en ? { en: t.en, es: esTourPath(t) } : { es: esTourPath(t) };
  ES[`tours/${t.slug}`] = {
    cluster: `tour:${t.key}`, title: t.title, description: t.description, keywords: t.keywords,
    eyebrow: "Excursiones · Nasáu", h1: t.name, intro: t.intro,
    cta: `Reservar desde $${t.price}`, ctaTo: `/tours?book=${t.id}`, cta2: "Todas las excursiones", cta2To: "/es/tours",
    serviceId: t.id, priceFrom: "/tours", priceLabel: "Precio actual por persona",
    cards: ES_TOURS.filter((x) => x !== t).map((x) => card(x.name, `Desde $${x.price} por persona.`, esTourPath(x)))
      .concat([card("Taxi al puerto o al hotel", "Traslados con tarifa fija por todo Nasáu.", "/es/taxi")]),
    stepsTitle: "Qué incluye", steps: t.points,
    note: "Precios en dólares (USD) por persona. Plazas limitadas en temporada alta: reserva con antelación.",
    faq: t.faq,
  };
});
ES.tours.cards = ES_TOURS.map((x) => card(x.name, `Desde $${x.price} por persona.`, esTourPath(x)));
UK.taxi.popular = TRIPS.map((t) => popular("uk", t));
CA.taxi.popular = TRIPS.map((t) => popular("ca", t));

// Europe (de, fr, it, nl) + US pages, built from one phrase book per language.
const EU = {
  de: {
    place: { "LPIA Airport": "Flughafen LPIA", "Nassau Cruise Port": "Kreuzfahrthafen Nassau" },
    home: {
      title: "Taxi Nassau Bahamas | Flughafentransfer LPIA, Atlantis & Ausflüge",
      description: "Lizenziertes Taxi in Nassau, Bahamas, rund um die Uhr: Flughafentransfer ab LPIA ab $35 nach Atlantis, Paradise Island, Baha Mar, Cable Beach und zum Kreuzfahrthafen. Ausflüge und Mietwagen online buchen.",
      keywords: "Taxi Nassau, Taxi Bahamas, Flughafentransfer Nassau, LPIA Transfer, Atlantis Transfer, Paradise Island, Bahamas Urlaub, Ausflüge Nassau, Delfinschwimmen Bahamas, Landausflug Nassau Kreuzfahrt, Mietwagen Nassau",
      eyebrow: "Nassau · Bahamas", h1: "Ihr zuverlässiges Taxi in Nassau, Bahamas",
      intro: "Lizenzierte einheimische Fahrer, Festpreise und Live-GPS-Tracking. Wir holen Sie am Flughafen LPIA, im Hotel oder am Kreuzfahrthafen ab, Tag und Nacht.",
      cta: "Taxi buchen", cta2: "Ausflüge ansehen",
      cards: [["Flughafentransfer", "Vom Flughafen LPIA nach Cable Beach, Baha Mar, Atlantis und Downtown ab $35. Wir verfolgen Ihren Flug.", "/taxi"],
        ["Ausflüge & Touren", "Delfinschwimmen, Blue Lagoon Island, Atlantis, Strände und Stadtführungen mit einheimischen Guides.", "/tours"],
        ["Mietwagen", "Lieferung zum Flughafen oder Hotel. Hinweis: Auf den Bahamas herrscht Linksverkehr.", "/rentals"]],
      stepsTitle: "So buchen Sie", steps: ["Start und Ziel wählen, der Preis erscheint sofort.", "Personen, Gepäck oder Kindersitz hinzufügen.", "Online mit Karte oder PayPal bezahlen und Bestätigung per E-Mail erhalten."],
      note: "Preise in US-Dollar (USD). Der Bahama-Dollar ist 1:1 an den US-Dollar gekoppelt. Europäische Karten funktionieren normal, Ihre Bank rechnet von Euro um.",
      faq: [["Was kostet ein Taxi vom Flughafen Nassau zum Hotel?", "Transfers ab LPIA beginnen bei $35 für zwei Personen. Den genauen Preis sehen Sie bei der Buchung."],
        ["Kann ich mit Kreditkarte zahlen?", "Ja, mit Visa, Mastercard oder PayPal online."],
        ["Wie komme ich aus Deutschland nach Nassau?", "Meist mit Umstieg in Miami, Atlanta, New York oder London. Wir verfolgen Ihren Anschlussflug und warten bei Verspätung."]],
    },
    taxi: {
      title: "Flughafentaxi Nassau (LPIA) | Festpreise nach Atlantis, Baha Mar & Cable Beach",
      description: "Taxi in Nassau vorab buchen: Festpreise vom Flughafen LPIA nach Atlantis, Paradise Island, Baha Mar, Cable Beach, Downtown und zum Kreuzfahrthafen. Lizenzierte Fahrer, Flugverfolgung, Kindersitze.",
      keywords: "Flughafentaxi Nassau, Taxi LPIA, Taxi Preise Nassau, Taxi Atlantis, Taxi Baha Mar, Taxi Cable Beach, Taxi Kreuzfahrthafen Nassau",
      eyebrow: "Taxi · Nassau", h1: "Taxi in Nassau zum Festpreis",
      intro: "Sie sehen den Preis vor der Buchung, ohne Taxameter. Beliebte Strecken zwischen Flughafen, Hotels, Downtown und Kreuzfahrthafen.",
      cta: "Preise ansehen & buchen", cta2: "Angebot anfragen",
      cards: [["Flughafen LPIA", "Abholung mit Flugverfolgung. Ab $35.", "/taxi"], ["Kreuzfahrthafen", "Abholung am Prince George Wharf für Strände, Atlantis oder Ausflüge.", "/taxi"], ["Mehrere Stopps", "Beliebig viele Stopps, jede Teilstrecke zum eigenen Festpreis.", "/taxi"]],
      stepsTitle: "In 1 Minute gebucht", steps: ["Start und Ziel wählen.", "Datum, Uhrzeit und Personen angeben.", "Online bezahlen und am Reisetag live verfolgen."],
      note: "Die ersten zwei Fahrgäste sind inklusive, jeder weitere kostet einen kleinen Aufpreis. Kindersitz $2.",
      faq: [["Sind die Preise fest?", "Ja. Veröffentlichte Strecken haben Festpreise, ohne Überraschungen."], ["Was passiert bei Flugverspätung?", "Wir verfolgen Ihren Flug und der Fahrer passt sich an die echte Landezeit an."]],
    },
    tours: {
      title: "Ausflüge Nassau Bahamas | Delfine, Blue Lagoon, Atlantis & Landausflüge",
      description: "Ausflüge in Nassau mit einheimischen Guides: Delfinschwimmen, Blue Lagoon Island, Atlantis, Exuma-Schweine, Stadtführung und Landausflüge für Kreuzfahrtgäste. Online buchen.",
      keywords: "Ausflüge Nassau, Touren Bahamas, Delfinschwimmen Nassau, Blue Lagoon Bahamas, Atlantis Ausflug, Landausflug Nassau, schwimmende Schweine Exuma",
      eyebrow: "Ausflüge · Bahamas", h1: "Ausflüge in Nassau für jeden Geschmack",
      intro: "Strandtage, Delfine, Geschichte und karibische Küche. Ideal für Kreuzfahrtgäste: Sie sind rechtzeitig zurück am Schiff.",
      cta: "Alle Ausflüge ansehen", cta2: "Taxi buchen",
      stepsTitle: "So funktioniert es", steps: ["Ausflug und Datum wählen.", "Anzahl der Personen angeben.", "Online bezahlen und Abholdetails erhalten."],
      note: "Preise in USD pro Person. Abholung im Hotel und am Kreuzfahrthafen.",
      faq: [["Eignen sich die Ausflüge für Kreuzfahrtgäste?", "Ja, die Zeiten passen zu Ihrem Hafenaufenthalt und Sie sind pünktlich zurück am Schiff."]],
    },
    trip: { title: (f, d, p) => `Taxi ${f} → ${d} | $${p} Festpreis · Nassau`, desc: (f, d, p) => `Taxi vom ${f} nach ${d} in Nassau, Bahamas: $${p} Festpreis für zwei Personen, lizenzierte Fahrer rund um die Uhr, Live-GPS-Tracking.`,
      h1: (f, d) => `Taxi vom ${f} nach ${d}`, intro: (f, d, p) => `${f} → ${d} für $${p} für die ersten zwei Fahrgäste. Kein Taxameter: Sie sehen den Preis vor der Buchung.`,
      cta: (p) => `Für $${p} buchen`, other: "Weitere Strecken", priceLabel: "Aktueller Preis", from: (p) => `Festpreis ab $${p}.`,
      faq: (f, d, p) => [[`Was kostet das Taxi vom ${f} nach ${d}?`, `$${p} für zwei Personen, Festpreis.`]] },
  },
  fr: {
    place: { "LPIA Airport": "l'aéroport LPIA", "Nassau Cruise Port": "le port de croisière de Nassau" },
    home: {
      title: "Taxi Nassau Bahamas | Transfert aéroport LPIA, Atlantis et excursions",
      description: "Taxi agréé à Nassau, Bahamas, 24h/24 : transfert depuis l'aéroport LPIA dès 35 $ vers Atlantis, Paradise Island, Baha Mar, Cable Beach et le port de croisière. Excursions et location de voiture en ligne.",
      keywords: "taxi Nassau, taxi Bahamas, transfert aéroport Nassau, navette aéroport LPIA, transfert Atlantis, Paradise Island, vacances Bahamas, excursions Nassau, nager avec les dauphins Bahamas, escale croisière Nassau, voyage Bahamas Québec",
      eyebrow: "Nassau · Bahamas", h1: "Votre taxi de confiance à Nassau, Bahamas",
      intro: "Chauffeurs locaux agréés, tarifs fixes et suivi GPS en direct. Nous vous accueillons à l'aéroport LPIA, à votre hôtel ou au port de croisière, jour et nuit.",
      cta: "Réserver un taxi", cta2: "Voir les excursions",
      cards: [["Transferts aéroport", "De l'aéroport LPIA vers Cable Beach, Baha Mar, Atlantis et le centre dès 35 $. Nous suivons votre vol.", "/taxi"],
        ["Excursions et visites", "Nage avec les dauphins, Blue Lagoon Island, Atlantis, plages et histoire de Nassau avec des guides locaux.", "/tours"],
        ["Location de voiture", "Livraison à l'aéroport ou à l'hôtel. Attention : aux Bahamas, on roule à gauche.", "/rentals"]],
      stepsTitle: "Comment réserver", steps: ["Choisissez le départ et l'arrivée : le prix s'affiche aussitôt.", "Ajoutez passagers, bagages ou siège enfant.", "Payez en ligne par carte ou PayPal et recevez la confirmation par e-mail."],
      note: "Prix en dollars américains (USD). Le dollar bahaméen vaut 1:1 le dollar américain. Les cartes européennes et canadiennes fonctionnent normalement.",
      faq: [["Combien coûte un taxi de l'aéroport de Nassau à l'hôtel ?", "Les transferts depuis LPIA commencent à 35 $ pour deux personnes. Le prix exact s'affiche à la réservation."],
        ["Puis-je payer par carte ?", "Oui, par Visa, Mastercard ou PayPal en ligne."],
        ["Parlez-vous français ?", "La réservation en ligne est disponible en français et vous pouvez nous écrire sur WhatsApp à tout moment."]],
    },
    taxi: {
      title: "Taxi aéroport Nassau (LPIA) | Tarifs fixes vers Atlantis, Baha Mar et Cable Beach",
      description: "Réservez votre taxi à Nassau : tarifs fixes depuis l'aéroport LPIA vers Atlantis, Paradise Island, Baha Mar, Cable Beach, le centre et le port de croisière. Chauffeurs agréés, suivi de vol, sièges enfant.",
      keywords: "taxi aéroport Nassau, taxi LPIA, prix taxi Nassau, taxi Atlantis, taxi Baha Mar, taxi Cable Beach, taxi port croisière Nassau",
      eyebrow: "Taxi · Nassau", h1: "Taxi à Nassau à tarif fixe",
      intro: "Vous voyez le prix avant de réserver, sans compteur. Trajets populaires entre l'aéroport, les hôtels, le centre et le port de croisière.",
      cta: "Voir les tarifs et réserver", cta2: "Demander un devis",
      cards: [["Aéroport LPIA", "Accueil avec suivi de vol. Dès 35 $.", "/taxi"], ["Port de croisière", "Prise en charge à Prince George Wharf pour les plages, Atlantis ou les excursions.", "/taxi"], ["Plusieurs arrêts", "Ajoutez autant d'arrêts que vous voulez, chaque trajet à son tarif.", "/taxi"]],
      stepsTitle: "Réservez en 1 minute", steps: ["Choisissez le départ et l'arrivée.", "Indiquez date, heure et passagers.", "Payez en ligne et suivez votre chauffeur en direct."],
      note: "Deux premiers passagers inclus, petit supplément par passager supplémentaire. Siège enfant 2 $.",
      faq: [["Les prix sont-ils fixes ?", "Oui. Les trajets publiés ont un tarif fixe, sans surprise."], ["Et si mon vol est en retard ?", "Nous suivons votre vol et le chauffeur s'adapte à l'heure réelle d'arrivée."]],
    },
    tours: {
      title: "Excursions Nassau Bahamas | Dauphins, Blue Lagoon, Atlantis et escales",
      description: "Excursions à Nassau avec des guides locaux : nage avec les dauphins, Blue Lagoon Island, Atlantis, cochons d'Exuma, tour de ville et excursions d'escale. Réservation en ligne.",
      keywords: "excursions Nassau, visites Bahamas, nager avec les dauphins Nassau, Blue Lagoon Bahamas, excursion Atlantis, escale croisière Nassau, cochons nageurs Exuma",
      eyebrow: "Excursions · Bahamas", h1: "Excursions à Nassau pour tous",
      intro: "Journées plage, dauphins, histoire et cuisine locale. Idéal en escale : vous êtes de retour au navire à temps.",
      cta: "Voir toutes les excursions", cta2: "Réserver un taxi",
      stepsTitle: "Comment ça marche", steps: ["Choisissez l'excursion et la date.", "Indiquez le nombre de personnes.", "Payez en ligne et recevez les détails de prise en charge."],
      note: "Prix en USD par personne. Prise en charge à l'hôtel et au port de croisière.",
      faq: [["Conviennent-elles aux croisiéristes ?", "Oui, les horaires s'adaptent à votre escale et vous êtes de retour au navire à temps."]],
    },
    trip: { title: (f, d, p) => `Taxi ${f.replace(/^(l'|le )/, "")} → ${d} | ${p} $ tarif fixe · Nassau`, desc: (f, d, p) => `Taxi depuis ${f} vers ${d} à Nassau, Bahamas : ${p} $ tarif fixe pour deux personnes, chauffeurs agréés 24h/24, suivi GPS en direct.`,
      h1: (f, d) => `Taxi depuis ${f} vers ${d}`, intro: (f, d, p) => `Depuis ${f} vers ${d} pour ${p} $ pour les deux premiers passagers. Sans compteur : vous voyez le prix avant de réserver.`,
      cta: (p) => `Réserver pour ${p} $`, other: "Autres trajets", priceLabel: "Tarif actuel", from: (p) => `Tarif fixe dès ${p} $.`,
      faq: (f, d, p) => [[`Combien coûte le taxi depuis ${f} vers ${d} ?`, `${p} $ pour deux personnes, tarif fixe.`]] },
  },
  it: {
    place: { "LPIA Airport": "l'aeroporto LPIA", "Nassau Cruise Port": "il porto crociere di Nassau" },
    home: {
      title: "Taxi Nassau Bahamas | Transfer aeroporto LPIA, Atlantis ed escursioni",
      description: "Taxi autorizzato a Nassau, Bahamas, 24 ore su 24: transfer dall'aeroporto LPIA da $35 per Atlantis, Paradise Island, Baha Mar, Cable Beach e porto crociere. Escursioni e noleggio auto online.",
      keywords: "taxi Nassau, taxi Bahamas, transfer aeroporto Nassau, transfer LPIA, transfer Atlantis, Paradise Island, vacanze Bahamas, escursioni Nassau, nuotare con i delfini Bahamas, escursioni crociera Nassau, noleggio auto Nassau",
      eyebrow: "Nassau · Bahamas", h1: "Il tuo taxi di fiducia a Nassau, Bahamas",
      intro: "Autisti locali autorizzati, tariffe fisse e tracciamento GPS in tempo reale. Ti aspettiamo all'aeroporto LPIA, in hotel o al porto crociere, giorno e notte.",
      cta: "Prenota un taxi", cta2: "Vedi le escursioni",
      cards: [["Transfer aeroporto", "Dall'aeroporto LPIA a Cable Beach, Baha Mar, Atlantis e centro da $35. Seguiamo il tuo volo.", "/taxi"],
        ["Escursioni e tour", "Nuoto con i delfini, Blue Lagoon Island, Atlantis, spiagge e storia di Nassau con guide locali.", "/tours"],
        ["Noleggio auto", "Consegna in aeroporto o in hotel. Ricorda: alle Bahamas si guida a sinistra.", "/rentals"]],
      stepsTitle: "Come prenotare", steps: ["Scegli partenza e destinazione: il prezzo appare subito.", "Aggiungi passeggeri, bagagli o seggiolino.", "Paga online con carta o PayPal e ricevi la conferma via e-mail."],
      note: "Prezzi in dollari USA (USD). Il dollaro delle Bahamas vale 1:1 il dollaro USA. Le carte europee funzionano normalmente.",
      faq: [["Quanto costa un taxi dall'aeroporto di Nassau all'hotel?", "I transfer da LPIA partono da $35 per due persone. Il prezzo esatto compare al momento della prenotazione."],
        ["Posso pagare con carta?", "Sì, con Visa, Mastercard o PayPal online."],
        ["Come si arriva a Nassau dall'Italia?", "Di solito con scalo a Miami, New York, Atlanta o Londra. Seguiamo il tuo volo e aspettiamo in caso di ritardo."]],
    },
    taxi: {
      title: "Taxi aeroporto Nassau (LPIA) | Tariffe fisse per Atlantis, Baha Mar e Cable Beach",
      description: "Prenota il taxi a Nassau: tariffe fisse dall'aeroporto LPIA per Atlantis, Paradise Island, Baha Mar, Cable Beach, centro e porto crociere. Autisti autorizzati, monitoraggio voli, seggiolini.",
      keywords: "taxi aeroporto Nassau, taxi LPIA, prezzi taxi Nassau, taxi Atlantis, taxi Baha Mar, taxi Cable Beach, taxi porto crociere Nassau",
      eyebrow: "Taxi · Nassau", h1: "Taxi a Nassau a tariffa fissa",
      intro: "Vedi il prezzo prima di prenotare, senza tassametro. Tratte popolari tra aeroporto, hotel, centro e porto crociere.",
      cta: "Vedi tariffe e prenota", cta2: "Richiedi un preventivo",
      cards: [["Aeroporto LPIA", "Accoglienza con monitoraggio del volo. Da $35.", "/taxi"], ["Porto crociere", "Ritiro al Prince George Wharf per spiagge, Atlantis o escursioni.", "/taxi"], ["Più fermate", "Aggiungi tutte le fermate che vuoi, ogni tratta con la sua tariffa.", "/taxi"]],
      stepsTitle: "Prenota in 1 minuto", steps: ["Scegli partenza e destinazione.", "Indica data, ora e passeggeri.", "Paga online e segui l'autista in tempo reale."],
      note: "Primi due passeggeri inclusi, piccolo supplemento per ogni passeggero in più. Seggiolino $2.",
      faq: [["Le tariffe sono fisse?", "Sì. Le tratte pubblicate hanno tariffa fissa, senza sorprese."], ["E se il volo è in ritardo?", "Seguiamo il tuo volo e l'autista si adegua all'orario reale di arrivo."]],
    },
    tours: {
      title: "Escursioni Nassau Bahamas | Delfini, Blue Lagoon, Atlantis ed escursioni crociera",
      description: "Escursioni a Nassau con guide locali: nuoto con i delfini, Blue Lagoon Island, Atlantis, maialini di Exuma, tour della città ed escursioni per crocieristi. Prenota online.",
      keywords: "escursioni Nassau, tour Bahamas, nuotare con i delfini Nassau, Blue Lagoon Bahamas, escursione Atlantis, escursioni crociera Nassau, maialini Exuma",
      eyebrow: "Escursioni · Bahamas", h1: "Escursioni a Nassau per tutti",
      intro: "Giornate in spiaggia, delfini, storia e cucina locale. Perfette per i crocieristi: torni alla nave in tempo.",
      cta: "Vedi tutte le escursioni", cta2: "Prenota un taxi",
      stepsTitle: "Come funziona", steps: ["Scegli escursione e data.", "Indica il numero di persone.", "Paga online e ricevi i dettagli del ritiro."],
      note: "Prezzi in USD a persona. Ritiro in hotel e al porto crociere.",
      faq: [["Sono adatte ai crocieristi?", "Sì, gli orari si adattano allo scalo e torni alla nave in tempo."]],
    },
    trip: { title: (f, d, p) => `Taxi ${f.replace(/^(l'|il )/, "")} → ${d} | $${p} tariffa fissa · Nassau`, desc: (f, d, p) => `Taxi da ${f} a ${d} a Nassau, Bahamas: $${p} tariffa fissa per due persone, autisti autorizzati 24 ore su 24, GPS in tempo reale.`,
      h1: (f, d) => `Taxi da ${f} a ${d}`, intro: (f, d, p) => `Da ${f} a ${d} per $${p} per i primi due passeggeri. Senza tassametro: vedi il prezzo prima di prenotare.`,
      cta: (p) => `Prenota per $${p}`, other: "Altre tratte", priceLabel: "Tariffa attuale", from: (p) => `Tariffa fissa da $${p}.`,
      faq: (f, d, p) => [[`Quanto costa il taxi da ${f} a ${d}?`, `$${p} per due persone, tariffa fissa.`]] },
  },
  nl: {
    place: { "LPIA Airport": "luchthaven LPIA", "Nassau Cruise Port": "cruisehaven Nassau" },
    home: {
      title: "Taxi Nassau Bahama's | Luchthaventransfer LPIA, Atlantis & excursies",
      description: "Erkende taxi in Nassau, Bahama's, 24/7: luchthaventransfer vanaf LPIA vanaf $35 naar Atlantis, Paradise Island, Baha Mar, Cable Beach en de cruisehaven. Excursies en autohuur online boeken.",
      keywords: "taxi Nassau, taxi Bahama's, luchthaventransfer Nassau, transfer LPIA, transfer Atlantis, Paradise Island, vakantie Bahama's, excursies Nassau, zwemmen met dolfijnen Bahama's, cruise excursie Nassau, autohuur Nassau",
      eyebrow: "Nassau · Bahama's", h1: "Uw betrouwbare taxi in Nassau, Bahama's",
      intro: "Erkende lokale chauffeurs, vaste prijzen en live GPS-tracking. We halen u op bij luchthaven LPIA, uw hotel of de cruisehaven, dag en nacht.",
      cta: "Taxi boeken", cta2: "Excursies bekijken",
      cards: [["Luchthaventransfers", "Van luchthaven LPIA naar Cable Beach, Baha Mar, Atlantis en het centrum vanaf $35. We volgen uw vlucht.", "/taxi"],
        ["Excursies & tours", "Zwemmen met dolfijnen, Blue Lagoon Island, Atlantis, stranden en de geschiedenis van Nassau met lokale gidsen.", "/tours"],
        ["Autohuur", "Bezorgd op de luchthaven of bij uw hotel. Let op: op de Bahama's rijdt men links.", "/rentals"]],
      stepsTitle: "Zo boekt u", steps: ["Kies vertrek en bestemming: de prijs verschijnt direct.", "Voeg passagiers, bagage of een kinderzitje toe.", "Betaal online met kaart of PayPal en ontvang de bevestiging per e-mail."],
      note: "Prijzen in Amerikaanse dollars (USD). De Bahamaanse dollar staat 1:1 met de Amerikaanse dollar. Europese kaarten werken gewoon.",
      faq: [["Wat kost een taxi van de luchthaven van Nassau naar mijn hotel?", "Transfers vanaf LPIA beginnen bij $35 voor twee personen. U ziet de exacte prijs bij het boeken."],
        ["Kan ik met een creditcard betalen?", "Ja, met Visa, Mastercard of PayPal online."],
        ["Hoe reis ik vanuit Nederland of België naar Nassau?", "Meestal met een overstap in Miami, Atlanta, New York of Londen. We volgen uw aansluitende vlucht en wachten bij vertraging."]],
    },
    taxi: {
      title: "Luchthaventaxi Nassau (LPIA) | Vaste prijzen naar Atlantis, Baha Mar & Cable Beach",
      description: "Boek uw taxi in Nassau vooraf: vaste prijzen van luchthaven LPIA naar Atlantis, Paradise Island, Baha Mar, Cable Beach, het centrum en de cruisehaven. Erkende chauffeurs, vluchtvolging, kinderzitjes.",
      keywords: "luchthaventaxi Nassau, taxi LPIA, taxiprijzen Nassau, taxi Atlantis, taxi Baha Mar, taxi Cable Beach, taxi cruisehaven Nassau",
      eyebrow: "Taxi · Nassau", h1: "Taxi in Nassau tegen een vaste prijs",
      intro: "U ziet de prijs vóór het boeken, zonder taximeter. Populaire ritten tussen luchthaven, hotels, centrum en cruisehaven.",
      cta: "Prijzen bekijken & boeken", cta2: "Offerte aanvragen",
      cards: [["Luchthaven LPIA", "Ophalen met vluchtvolging. Vanaf $35.", "/taxi"], ["Cruisehaven", "Ophalen bij Prince George Wharf voor stranden, Atlantis of excursies.", "/taxi"], ["Meerdere stops", "Voeg zoveel stops toe als u wilt, elk deel tegen zijn eigen vaste prijs.", "/taxi"]],
      stepsTitle: "In 1 minuut geboekt", steps: ["Kies vertrek en bestemming.", "Geef datum, tijd en aantal passagiers op.", "Betaal online en volg uw chauffeur live."],
      note: "Eerste twee passagiers inbegrepen, kleine toeslag per extra passagier. Kinderzitje $2.",
      faq: [["Zijn de prijzen vast?", "Ja. Gepubliceerde ritten hebben een vaste prijs, zonder verrassingen."], ["Wat als mijn vlucht vertraagd is?", "We volgen uw vlucht en de chauffeur past zich aan de echte landingstijd aan."]],
    },
    tours: {
      title: "Excursies Nassau Bahama's | Dolfijnen, Blue Lagoon, Atlantis & cruise-excursies",
      description: "Excursies in Nassau met lokale gidsen: zwemmen met dolfijnen, Blue Lagoon Island, Atlantis, zwemmende varkens van Exuma, stadstour en excursies voor cruisegasten. Online boeken.",
      keywords: "excursies Nassau, tours Bahama's, zwemmen met dolfijnen Nassau, Blue Lagoon Bahama's, excursie Atlantis, cruise excursie Nassau, zwemmende varkens Exuma",
      eyebrow: "Excursies · Bahama's", h1: "Excursies in Nassau voor iedereen",
      intro: "Stranddagen, dolfijnen, geschiedenis en lokale keuken. Ideaal voor cruisegasten: u bent op tijd terug bij het schip.",
      cta: "Alle excursies bekijken", cta2: "Taxi boeken",
      stepsTitle: "Hoe het werkt", steps: ["Kies de excursie en datum.", "Geef het aantal personen op.", "Betaal online en ontvang de ophaalgegevens."],
      note: "Prijzen in USD per persoon. Ophalen bij hotels en de cruisehaven.",
      faq: [["Zijn ze geschikt voor cruisegasten?", "Ja, de tijden passen bij uw aanlegtijd en u bent op tijd terug bij het schip."]],
    },
    trip: { title: (f, d, p) => `Taxi ${f} → ${d} | $${p} vaste prijs · Nassau`, desc: (f, d, p) => `Taxi van ${f} naar ${d} in Nassau, Bahama's: $${p} vaste prijs voor twee personen, erkende chauffeurs 24/7, live GPS-tracking.`,
      h1: (f, d) => `Taxi van ${f} naar ${d}`, intro: (f, d, p) => `${f} → ${d} voor $${p} voor de eerste twee passagiers. Geen taximeter: u ziet de prijs vóór het boeken.`,
      cta: (p) => `Boek voor $${p}`, other: "Andere ritten", priceLabel: "Huidige prijs", from: (p) => `Vaste prijs vanaf $${p}.`,
      faq: (f, d, p) => [[`Wat kost de taxi van ${f} naar ${d}?`, `$${p} voor twee personen, vaste prijs.`]] },
  },
};

const toPage = (src, extra = {}) => ({
  ...src, ...extra,
  cards: (extra.cards || src.cards || []).map((c) => (Array.isArray(c) ? card(...c) : c)),
  faq: src.faq.map((f) => (Array.isArray(f) ? { q: f[0], a: f[1] } : f)),
});
const TOUR_NAMES = { dolphin: "Dolphin Swim · Blue Lagoon Island", "blue-lagoon": "Blue Lagoon Island Beach Day", atlantis: "Paradise Island & Atlantis Tour" };
const tourCards = () => ES_TOURS.map((x) => card(TOUR_NAMES[x.key], `$${x.price}`, x.en || "/tours"));

const EU_PAGES = {};
Object.entries(EU).forEach(([lk, L]) => {
  const tripPath2 = (t) => `/${lk}/taxi/${t.slug.uk}`;
  const pl = (s) => L.place[s] || s;
  const P = {
    "": toPage(L.home),
    taxi: toPage(L.taxi, { cta2To: "/quote", popular: TRIPS.map((t) => card(`${pl(t.from.en)} → ${t.to.en}`, `$${t.price}`, tripPath2(t))) }),
    tours: toPage(L.tours, { ctaTo: "/tours", cta2To: "/taxi", cards: tourCards() }),
  };
  TRIPS.forEach((t) => {
    const f = pl(t.from.en), d = t.to.en, p = t.price;
    P[`taxi/${t.slug.uk}`] = toPage({
      cluster: `trip:${t.key}`, title: L.trip.title(f, d, p), description: L.trip.desc(f, d, p),
      keywords: `taxi ${t.from.en} ${d}, taxi Nassau ${d}, ${d} transfer, ${f} ${d}`,
      eyebrow: L.taxi.eyebrow, h1: L.trip.h1(f, d), intro: L.trip.intro(f, d, p),
      cta: L.trip.cta(p), ctaTo: `/taxi?book=${t.serviceId}`, cta2: L.trip.other, cta2To: `/${lk}/taxi`,
      serviceId: t.serviceId, priceLabel: L.trip.priceLabel,
      cards: TRIPS.filter((x) => x !== t).slice(0, 3).map((x) => card(`${pl(x.from.en)} → ${x.to.en}`, L.trip.from(x.price), tripPath2(x))),
      stepsTitle: L.taxi.stepsTitle, steps: L.taxi.steps, note: L.taxi.note, faq: L.trip.faq(f, d, p).concat(L.taxi.faq),
    });
    CLUSTERS[`trip:${t.key}`][lk] = tripPath2(t);
  });
  CLUSTERS.home[lk] = `/${lk}`;
  CLUSTERS.taxi[lk] = `/${lk}/taxi`;
  CLUSTERS.tours[lk] = `/${lk}/tours`;
  EU_PAGES[lk] = P;
});

const US = {
  "": {
    title: "Nassau Taxi for US Travelers | LPIA Airport Transfers, Cruise Port Rides & Bahamas Tours",
    description: "Nassau, Bahamas taxi for American travelers: LPIA airport transfers from $35 to Atlantis, Paradise Island, Baha Mar and Cable Beach, cruise-port pickups and shore excursions. Licensed 24/7 drivers, fixed fares, book online in 60 seconds.",
    keywords: "Nassau taxi, Nassau airport transfer, Bahamas taxi from Miami, LPIA shuttle, Atlantis airport transfer, Nassau cruise port taxi, Nassau shore excursions, Bahamas vacation from USA, Nassau private driver, Paradise Island taxi",
    eyebrow: "Nassau · Bahamas · for US travelers",
    h1: "Your Nassau ride, booked before you take off",
    intro: "Flying in from Miami, Fort Lauderdale, New York, Atlanta or Charlotte? Your licensed driver meets you at LPIA, with fixed fares, live GPS tracking and help with your bags. Cruising in? We pick up right outside the terminal.",
    cta: "Book a taxi", cta2: "See excursions",
    cards: [card("Airport transfers", "LPIA to Cable Beach, Baha Mar, Atlantis and downtown from $35. We track your flight from any US city.", "/taxi"),
      card("Cruise shore excursions", "Beach days, dolphins, Atlantis and island tours timed to have you back on board early.", "/tours"),
      card("Car rentals", "Delivered to the airport or your hotel. Heads up: the Bahamas drives on the left.", "/rentals")],
    stepsTitle: "How booking works",
    steps: ["Pick your pickup and drop-off and see the fare instantly.", "Add passengers, luggage or a child seat.", "Pay online with any US card or PayPal and get your confirmation by email and text."],
    note: "Prices are in US dollars, and the Bahamian dollar is 1:1 with the US dollar. US cards work as normal, with no currency conversion.",
    faq: [{ q: "How much is a taxi from Nassau airport to Atlantis?", a: "Airport to Atlantis / Paradise Island is a $45 fixed fare for two people. You'll see the exact fare before you pay." },
      { q: "Do I need a passport for the Bahamas?", a: "US citizens flying in need a valid passport. Cruise passengers on closed-loop sailings should check with their cruise line." },
      { q: "Can you pick us up from the cruise ship?", a: "Yes. We meet you outside the Nassau Cruise Port terminal at Prince George Wharf and get you back well before all-aboard." }],
  },
  taxi: {
    title: "Nassau Airport Taxi (LPIA) for US Travelers | Fixed Fares to Atlantis, Baha Mar & Cable Beach",
    description: "Pre-book your Nassau airport taxi from the US: fixed fares from LPIA to Atlantis, Paradise Island, Baha Mar, Cable Beach, downtown and the cruise port. Licensed drivers, flight tracking, child seats.",
    keywords: "Nassau airport taxi, LPIA taxi fare, Nassau taxi prices, Atlantis airport shuttle, Baha Mar transfer, Cable Beach taxi, Nassau cruise port taxi, Bahamas airport pickup",
    eyebrow: "Taxi · Nassau", h1: "Fixed-fare Nassau taxis, pre-booked from home",
    intro: "See the fare before you book, with no meter and no haggling at arrivals. Popular routes include the airport, Cable Beach and Paradise Island resorts, downtown and the cruise port.",
    cta: "See fares & book", cta2: "Get a quote", cta2To: "/quote",
    cards: UK.taxi.cards, stepsTitle: "Book in a minute", steps: UK.taxi.steps, note: UK.taxi.note, faq: UK.taxi.faq,
  },
};
TRIPS.forEach((t) => {
  t.slug.us = t.slug.uk;
  US[`taxi/${t.slug.us}`] = { ...tripPageEn("us", t), cluster: `trip:${t.key}` };
  CLUSTERS[`trip:${t.key}`]["en-US"] = tripPath("us", t);
});
US.taxi.popular = TRIPS.map((t) => popular("us", t));
CLUSTERS.home["en-US"] = "/us";
CLUSTERS.taxi["en-US"] = "/us/taxi";

export const LOCALES = {
  es: { lang: "es", hreflang: "es", ogLocale: "es_ES", gt: "es", label: "Español", country: "ES", pages: ES },
  zh: { lang: "zh-Hans", hreflang: "zh-Hans", ogLocale: "zh_CN", gt: "zh-CN", label: "中文", country: "CN", pages: ZH },
  ja: { lang: "ja", hreflang: "ja", ogLocale: "ja_JP", gt: "ja", label: "日本語", country: "JP", pages: JA },
  ko: { lang: "ko", hreflang: "ko", ogLocale: "ko_KR", gt: "ko", label: "한국어", country: "KR", pages: KO },
  uk: { lang: "en-GB", hreflang: "en-GB", ogLocale: "en_GB", gt: null, label: "UK", country: "GB", pages: UK },
  ca: { lang: "en-CA", hreflang: "en-CA", ogLocale: "en_CA", gt: null, label: "Canada", country: "CA", pages: CA },
  us: { lang: "en-US", hreflang: "en-US", ogLocale: "en_US", gt: null, label: "USA", country: "US", pages: US },
  de: { lang: "de", hreflang: "de", ogLocale: "de_DE", gt: "de", label: "Deutsch", country: "DE", pages: EU_PAGES.de },
  fr: { lang: "fr", hreflang: "fr", ogLocale: "fr_FR", gt: "fr", label: "Français", country: "FR", pages: EU_PAGES.fr },
  it: { lang: "it", hreflang: "it", ogLocale: "it_IT", gt: "it", label: "Italiano", country: "IT", pages: EU_PAGES.it },
  nl: { lang: "nl", hreflang: "nl", ogLocale: "nl_NL", gt: "nl", label: "Nederlands", country: "NL", pages: EU_PAGES.nl },
};

export const LOCALE_ROUTES = Object.entries(LOCALES).flatMap(([lk, loc]) =>
  Object.keys(loc.pages).map((pk) => ({ path: `/${lk}${pk ? "/" + pk : ""}`, lk, pk })));
