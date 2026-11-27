/** Topic labels are best-effort. Users can keep their own categories and book references. */
const topics = [
  ["交通与问路", /\b(?:airport|altitude|airline|aviation|boarding|bus|car|carriage|commute|customs|departure|destination|ferry|flight|gate|highway|journey|lane|luggage|map|navigation|passport|pedestrian|platform|rail|road|route|seat belt|station|street|subway|taxi|ticket|traffic|train|tram|trip|vehicle|visa)\b/],
  ["住宿与居家", /\b(?:apartment|bath|bathroom|bed|bedroom|blanket|check in|check out|cupboard|curtain|furniture|house|hotel|kitchen|laundry|living room|pillow|reception|rent|room|shower|sofa|towel|wardrobe)\b/],
  ["餐饮与食材", /\b(?:allergy|bake|beef|bread|breakfast|cafe|cake|cheese|chicken|coffee|cook|dessert|dinner|dish|drink|egg|fish|food|fruit|grape|ingredient|juice|lunch|meal|meat|menu|milk|pasta|pepper|plate|recipe|restaurant|rice|salad|sauce|snack|soup|spice|tea|vegetable|waiter|water|wine)\b/],
  ["购物与支付", /\b(?:bill|bookshop|cash|checkout|clothing|coat|coin|cost|coupon|credit card|currency|discount|exchange|jacket|market|money|pay|price|purchase|receipt|refund|sale|shoe|shop|size|store|supermarket|wallet)\b/],
  ["健康与应急", /\b(?:allergy|ambulance|appointment|bandage|cough|dentist|doctor|emergency|exercise|fever|first aid|headache|health|hospital|injury|medicine|nurse|pain|pharmacy|police|prescription|symptom|vaccine)\b/],
  ["工作与学习", /\b(?:assignment|business|classroom|computer|contract|course|deadline|dictionary|document|email|exam|interview|job|keyboard|lesson|manager|meeting|notebook|office|presentation|project|school|software|student|teacher|training|university)\b/],
  ["休闲与户外", /\b(?:art|beach|bicycle|camp|cinema|concert|cycle|festival|game|garden|hiking|museum|music|park|picnic|raincoat|sport|swim|theatre|umbrella|weather)\b/],
  ["沟通与时间", /\b(?:appointment|ask|call|could you|date|day|excuse me|friend|goodbye|greet|hello|help|hour|message|minute|month|please|sorry|thank you|understand|week|what time|year)\b/],
  ["自然与天气", /\b(?:animal|ant|bark|bee|bird|blossom|butterfly|cactus|cloud|coast|coral|desert|earth|feather|fern|flower|fog|forest|frost|frog|grass|hail|harbour|hill|insect|island|jungle|lake|leaf|lion|mammal|monkey|moon|mountain|ocean|petal|plant|pond|rain|reptile|river|root|seed|shark|shell|snow|soil|spider|storm|stream|sun|thunder|tide|tree|valley|volcano|waterfall|weather|whale|wildlife|wind)\b/],
  ["身体与运动", /\b(?:abdomen|abdominal|ankle|arm|artery|athlete|backstroke|badminton|baseball|basketball|biceps|boxing|chest|chin|cricket|cycling|dive|elbow|eye|face|finger|fitness|foot|football|forehead|golf|gym|gymnastics|hand|head|hip|hockey|joint|karate|knee|leg|lung|marathon|muscle|neck|nose|palm|race|rugby|run|shoulder|skate|ski|skin|soccer|spine|stretch|swimming|tennis|thigh|toe|tongue|tooth|volleyball|waist|wrist|yoga)\b/],
  ["公共服务与设施", /\b(?:authority|bank|border|bridge|building|citizen|civil|court|embassy|firefighter|government|insurance|law|library|license|licence|municipal|official|post office|public|recycle|registration|rescue|tax|town hall)\b/],
  ["工具与家务", /\b(?:appliance|bag|battery|bin|blade|broom|brush|bucket|cable|cloth|detergent|drill|dryer|fan|filter|glue|hammer|handle|hanger|iron|jar|knife|ladder|lamp|lock|mop|nail|needle|oven|paint|pan|pipe|plier|plug|pump|razor|rope|saw|scale|scissor|screw|shovel|sink|soap|socket|spanner|sponge|stove|tape|tool|tray|vacuum|washer|washing|wire|wrench)\b/],
  ["人物与关系", /\b(?:aunt|baby|boy|bride|brother|child|colleague|couple|cousin|daughter|father|fiance|fiancé|girl|grandchild|grandfather|grandmother|husband|infant|marriage|mother|neighbour|neighbor|parent|partner|sibling|sister|son|teenager|uncle|wedding|wife)\b/],
  ["科技与媒体", /\b(?:antenna|app|audio|broadcast|camera|channel|charger|chip|click|code|computer|console|data|diagram|digital|download|drive|file|hardware|headphone|internet|laptop|microphone|mobile|monitor|network|online|password|phone|pixel|printer|radio|screen|server|signal|smartphone|software|speaker|tablet|television|upload|video|website|wifi|wireless)\b/],
  ["服装与日常用品", /\b(?:belt|blouse|boot|bracelet|button|cap|collar|dress|earring|glove|hat|heel|jacket|jeans|jewellery|necklace|perfume|pocket|purse|raincoat|sandal|scarf|shirt|skirt|sleeve|sock|suit|sweater|t-shirt|tie|trouser|uniform|zip|zipper)\b/],
  ["情绪与感官", /\b(?:afraid|angry|ashamed|bored|calm|confident|confused|curious|disappointed|embarrassed|excited|feel|frustrated|glad|happy|hear|hungry|jealous|lonely|loud|nervous|proud|relieved|sad|scared|see|smell|sound|surprised|taste|thirsty|tired|touch|upset|worried)\b/],
] as const;

export const uncategorized = "通用与待整理";
export const dkTopicOrder: readonly string[] = [...topics.map(([name]) => name), uncategorized];
export const dkFormOrder: readonly string[] = ["单个词", "短语与搭配", "英式拼写标注", "美式拼写标注"];

export function dkTopics(word: string): string[] {
  const normalized = word.toLowerCase().replace(/\s*\((?:us|uk)\)/g, "").replace(/[-_/]/g, " ");
  const singular = normalized.replace(/\b([a-z]{2,})ies\b/g, "$1y").replace(/\b([a-z]{4,})s\b/g, "$1");
  return topics.filter(([, pattern]) => pattern.test(normalized) || pattern.test(singular)).map(([name]) => name);
}

export function dkForms(word: string): string[] {
  const term = word.replace(/\s*\([^)]*\)/g, "").trim();
  return [
    /\s/.test(term) ? "短语与搭配" : "单个词",
    ...(/\(UK\)/i.test(word) ? ["英式拼写标注"] : []),
    ...(/\(US\)/i.test(word) ? ["美式拼写标注"] : []),
  ];
}
