type QuizAnswer = { id: string; selected: number; correct: boolean; tag?: string };
export type QuizRecord = {
  id?: string; at: string; correct: number; total: number; weak: string[];
  answers?: QuizAnswer[];
};

type QuizQuestion = { id: string; prompt: string; audio?: string; options: string[];
  answer: number; explain: string; tag: string };
export const QUIZ_LENGTH = 10;
export function parseQuizHistory(raw?: string): QuizRecord[] {
  if (!raw) return [];
  try {
    const value = JSON.parse(raw);
    if (!Array.isArray(value)) return [];
    return value.filter(item =>
      item && typeof item.at === "string" && Number.isFinite(item.correct)
      && Number.isFinite(item.total) && Array.isArray(item.weak),
    ).slice(0, 10).map(item => ({
      id: typeof item.id === "string" ? item.id : undefined, at: item.at,
      correct: item.correct, total: item.total,
      weak: item.weak.filter((tag: unknown) => typeof tag === "string"),
      answers: Array.isArray(item.answers) ? item.answers.filter((answer: unknown): answer is QuizAnswer =>
        !!answer && typeof answer === "object" && "id" in answer && typeof answer.id === "string"
        && "selected" in answer && typeof answer.selected === "number"
        && "correct" in answer && typeof answer.correct === "boolean").slice(0, QUIZ_LENGTH) : undefined,
    }));
  } catch {
    return [];
  }
}
const firstRound: QuizQuestion[] = [
  {
    id: "starter-1",
    prompt: "入境时对方问：What is the purpose of your visit? 最合适的回答是？",
    audio: "What is the purpose of your visit?",
    options: ["I'm here on holiday for one week.", "I am a reservation.", "Yes, I have a receipt."],
    answer: 0,
    explain: "先说明目的（holiday），再补充停留时间。reservation 和 receipt 都答非所问。",
    tag: "机场入境",
  },
  {
    id: "starter-2",
    prompt: "酒店前台问：Do you have a reservation? 你想说明有预订并办理入住。",
    audio: "Good evening. Do you have a reservation?",
    options: ["Yes, I have a reservation under the name Li. Could I check in, please?", "No, I am a reservation.", "I want go to room now."],
    answer: 0,
    explain: "under the name Li 表示以 Li 的名字预订；Could I check in, please? 是礼貌请求。",
    tag: "酒店入住",
  },
  {
    id: "starter-3",
    prompt: "你有花生过敏。点餐时最清楚的表达是？",
    audio: "Are you ready to order?",
    options: ["I don't like peanuts.", "I have a peanut allergy.", "Peanut is not my favorite."],
    answer: 1,
    explain: "过敏是安全信息，需要明确说 allergy，而不是“不喜欢”。",
    tag: "餐厅点单",
  },
  {
    id: "starter-4",
    prompt: "你想问最近的地铁站，并请对方说慢一点。",
    audio: "Hello. How can I help you?",
    options: ["Where is the nearest subway station? Could you speak more slowly, please?", "Where nearest subway? Speak slow.", "Can I have a subway station, please?"],
    answer: 0,
    explain: "Could you…, please? 是礼貌请求；more slowly 比 slow 更自然。",
    tag: "问路求助",
  },
  {
    id: "starter-5",
    prompt: "boarding pass 的意思是？",
    options: ["登机牌", "行李牌", "登机口"],
    answer: 0,
    explain: "boarding pass = 登机牌；行李牌是 luggage tag，登机口是 gate。",
    tag: "高频词汇",
  },
  {
    id: "starter-6",
    prompt: "What time is the departure? 这句话在问什么？",
    options: ["几点出发 / 起飞", "几点到达", "几点登机"],
    answer: 0,
    explain: "departure 是出发、离港；到达是 arrival，登机是 boarding。",
    tag: "高频词汇",
  },
  {
    id: "starter-7",
    prompt: "在商店想索取收据，最自然的一句是？",
    options: ["Could I have a receipt, please?", "Give me a paper.", "I need a ticket."],
    answer: 0,
    explain: "receipt 是收据；ticket 是票，不是购物收据。",
    tag: "购物",
  },
  {
    id: "starter-8",
    prompt: "Which platform does the train leave from? 在问什么？",
    options: ["火车从哪个站台出发", "火车几点出发", "火车票在哪里买"],
    answer: 0,
    explain: "platform 是站台；这句话在确认站台，而不是时间或购票地点。",
    tag: "交通",
  },
  {
    id: "starter-9",
    prompt: "阅读酒店提示：Check-in starts at 3 p.m. 几点可以入住？",
    options: ["下午 3 点", "早上 7 点", "晚上 10 点"],
    answer: 0,
    explain: "Check-in starts at 3 p.m. 表示下午 3 点开始办理入住。",
    tag: "阅读理解",
  },
  {
    id: "starter-10",
    prompt: "阅读酒店提示：If you arrive late, what should you do?",
    options: ["Contact the front desk.", "Go directly to breakfast.", "Leave your passport at the door."],
    answer: 0,
    explain: "原文说晚到请联系前台（contact the front desk）。",
    tag: "阅读理解",
  },
];

const variants: QuizQuestion[] = [
  { id: "airport-stay", tag: "机场入境", prompt: "边检问 How long will you be staying? 你该回答什么？",
    audio: "How long will you be staying?", options: ["I'm staying for ten days.", "There are two of us.", "I'm at Gate 10."],
    answer: 0, explain: "How long 问停留多久，用 for ten days 给出时长。" },
  { id: "airport-connection", tag: "机场入境", prompt: "你想告诉工作人员，下一班飞机是转机航班。",
    options: ["I missed my baggage.", "I have a connecting flight.", "I am at passport control."],
    answer: 1, explain: "connecting flight 是中途衔接的转机航班。" },
  { id: "hotel-extra-key", tag: "酒店入住", prompt: "想向酒店前台再要一张房卡，应该怎么说？",
    options: ["Can I change my PIN?", "Could I get a spare key card?", "Could I have a hotel card?"],
    answer: 1, explain: "spare key card 指备用的房间门卡。" },
  { id: "hotel-bags", tag: "酒店入住", prompt: "你早到了，想先在酒店寄存行李。",
    options: ["Where can I buy a suitcase?", "Please book me a flight.", "Could you store my bags until check-in?"],
    answer: 2, explain: "store my bags 表示寄存，until check-in 说明寄存到入住时。" },
  { id: "restaurant-ingredients", tag: "餐厅点单", prompt: "你想确认这道菜是否含坚果，最清楚的问法是？",
    options: ["Do you sell nuts?", "Does this dish contain any nuts?", "Can I taste something sweet?"],
    answer: 1, explain: "Does this dish contain… 直接询问指定菜品是否含某种成分。" },
  { id: "restaurant-bill", tag: "餐厅点单", prompt: "用餐结束，需要请服务员拿账单。",
    options: ["Could we have the bill, please?", "Could we order another table?", "Can I see your passport?"],
    answer: 0, explain: "the bill 是餐厅账单，美式英语也常说 the check。" },
  { id: "directions-repeat", tag: "问路求助", prompt: "对方说得太快，你想请对方重复刚才的话。",
    options: ["Can I go faster?", "Could you say that again, please?", "Could you take me home?"],
    answer: 1, explain: "say that again 指重复刚才的话，语气清楚礼貌。" },
  { id: "directions-cross", tag: "问路求助", prompt: "You’ll see it on your left just after the traffic lights. 目的地在哪儿？",
    audio: "You'll see it on your left just after the traffic lights.",
    options: ["过红绿灯后左手边", "红绿灯前右手边", "过了桥再往右"],
    answer: 0, explain: "after 表示过了地标，on your left 指左手边。" },
  { id: "words-carry-on", tag: "高频词汇", prompt: "安检人员说 carry-on baggage，指什么？",
    options: ["托运的行李", "随身携带的行李", "遗失的行李"],
    answer: 1, explain: "carry-on baggage 是随身行李，checked baggage 是托运行李。" },
  { id: "words-connection", tag: "高频词汇", prompt: "在航班信息中 delayed 的意思是？",
    options: ["已登机", "已取消", "延误"],
    answer: 2, explain: "delayed 指推迟；cancelled 才是取消。" },
  { id: "shopping-return", tag: "购物", prompt: "试穿后发现尺码太小，怎样请店员找大一码？",
    options: ["Do you have this in a larger size?", "Is this the cheapest one?", "Can I change the color of my card?"],
    answer: 0, explain: "in a larger size 表示想要同款的大一码。" },
  { id: "transport-transfer", tag: "交通", prompt: "Change at Central for the airport line. 要怎么走？",
    audio: "Change at Central for the airport line.",
    options: ["在中央站换乘机场线", "到机场再换乘中央线", "中央站下车后走路到机场"],
    answer: 0, explain: "change at 表示在哪个站换乘，for 后面是要换去的线路。" },
  { id: "reading-breakfast", tag: "阅读理解", prompt: "Breakfast is served from 7 to 10 a.m. 上午 10:30 到达还能吃早餐吗？",
    options: ["能，早餐到中午", "不能，供餐已结束", "能，周末全天供应"],
    answer: 1, explain: "from 7 to 10 a.m. 明确规定早餐供餐时段。" },
];

const bank = [...firstRound, ...variants];

export function buildQuiz(history: QuizRecord[], focusTopic?: string | null): QuizQuestion[] {
  if (!history.length && !focusTopic) return firstRound;
  const lastAnswers = new Set(history[0]?.answers?.map(item => item.id));
  const priority = new Map<string, number>();
  history.slice(0, 3).forEach((record, index) => {
    for (const tag of new Set(record.weak)) {
      priority.set(tag, (priority.get(tag) ?? 0) + [12, 3, 1][index]);
    }
  });
  const score = (question: QuizQuestion) =>
    (priority.get(question.tag) ?? 0) + (lastAnswers.has(question.id) ? 0 : 8)
    + (question.tag === focusTopic ? 40 : 0);
  return [...bank].sort((a, b) => score(b) - score(a)).slice(0, QUIZ_LENGTH);
}

export function quizQuestion(id: string) {
  return bank.find(question => question.id === id);
}

