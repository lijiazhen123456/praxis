import DkVocabulary from "@/components/DkVocabulary";
import { useEffect, useRef, useState } from "react";
import { useLocation } from "umi";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Check,
  Headphones,
  ListChecks,
  MapPin,
  Mic,
  Network,
  Pause,
  Plane,
  RotateCcw,
  Target,
  Volume2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Draft, Journey, Panel, Workspace } from "@/components/MissionKit";
import { LoopNav, LoopOverview, type LoopStep } from "@/components/LearningLoop";
import QuickAsk from "@/components/QuickAsk";
import { VoiceInput } from "@/components/ChatVoice";
import { QUIZ_LENGTH, buildQuiz, parseQuizHistory, quizQuestion, type QuizRecord } from "@/lib/englishQuiz";
import EnglishSourceLab from "@/components/EnglishSourceLab";
import { dueLabel, isDue, loadSchedule, scheduleCard } from "@/lib/srs";
import {
  TravelCloud,
  EnglishWeekly,
  ExpressionCoach,
} from "@/components/TravelBackend";
import { useMission, type TravelWord } from "@/contexts/missions";
import { extraTravelWords, screenScenes, travelPracticalWords } from "@/lib/travelPractice";
import { useSpace } from "@/services/v0";

const scenes = [
  {
    id: "airport",
    label: "机场入境",
    cue: "What is the purpose of your visit?",
    translation: "你此行的目的是什么？",
    task: "告诉对方你来旅行，并说明计划停留一周。",
    sample: "I'm here on holiday. I'll be staying for one week.",
    words: ["purpose", "holiday", "stay"],
    note: "简短、清楚地说明旅行目的和停留时间。实际出入境问答应如实回答。",
    analysis: [
      "句式：I'm here on holiday. 比 I come to travel 更自然。",
      "听力：purpose 常与 of your visit 连读，先抓 visit 也能判断问题。",
      "易错：不要只回答 Yes，边检需要的是目的和停留时间。",
    ],
  },
  {
    id: "hotel",
    label: "酒店入住",
    cue: "Good evening. Do you have a reservation?",
    translation: "晚上好，你有预订吗？",
    task: "说明你有一个预订，并礼貌询问是否可以入住。",
    sample:
      "Yes, I have a reservation under the name Li. Could I check in, please?",
    words: ["reservation", "check in", "under the name"],
    note: "under the name… 表示以某人的名字预订。请求时可用 Could I…?",
    analysis: [
      "句式：I have a reservation under the name Li. under 不能换成 on。",
      "礼貌请求：Could I check in, please? 比 I want to check in 更自然。",
      "发音：reservation 重音在 va，结尾 -tion 读 /ʃən/。",
    ],
  },
  {
    id: "restaurant",
    label: "餐厅点单",
    cue: "Are you ready to order?",
    translation: "你准备好点餐了吗？",
    task: "点一杯水，并说明你不能吃花生。",
    sample: "Could I have a glass of water, please? I have a peanut allergy.",
    words: ["order", "allergy", "water"],
    note: "饮食过敏需要明确表达，不确定时请对方确认配料；不要只用 I don't like… 替代过敏信息。",
    analysis: [
      "安全表达：I have a … allergy. 比 I cannot eat… 更直接。",
      "点单：Could I have a glass of water, please? 是完整礼貌句。",
      "追问：Does this contain peanuts? 可用于确认配料。",
    ],
  },
  {
    id: "directions",
    label: "问路求助",
    cue: "Hello. How can I help you?",
    translation: "你好，有什么可以帮你？",
    task: "询问最近的地铁站在哪里，并请求对方说慢一点。",
    sample:
      "Excuse me, where is the nearest subway station? Could you speak more slowly, please?",
    words: ["nearest", "station", "slowly"],
    note: "听不清时可以请求放慢或重复，不必假装理解。",
    analysis: [
      "问路：Where is the nearest …? 先给地点，再补充交通方式。",
      "求助：Could you speak more slowly, please? 比 Speak slow 更礼貌。",
      "听力：nearest 的 /t/ 常弱读，注意不要和 near 混淆。",
    ],
  },
];
const builtInVocabulary = [
  {
    word: "reservation",
    sound: "/ˌrez.ɚˈveɪ.ʃən/",
    meaning: "预订",
    sentence: "I have a reservation under the name Li.",
    scene: "酒店",
  },
  {
    word: "boarding pass",
    sound: "/ˈbɔːr.dɪŋ pæs/",
    meaning: "登机牌",
    sentence: "Could I see your boarding pass, please?",
    scene: "机场",
  },
  {
    word: "departure",
    sound: "/dɪˈpɑːr.tʃɚ/",
    meaning: "出发；离港",
    sentence: "What time is the departure?",
    scene: "机场",
  },
  {
    word: "allergy",
    sound: "/ˈæl.ɚ.dʒi/",
    meaning: "过敏",
    sentence: "I have a peanut allergy.",
    scene: "餐厅",
  },
  {
    word: "receipt",
    sound: "/rɪˈsiːt/",
    meaning: "收据",
    sentence: "Could I have a receipt, please?",
    scene: "购物",
  },
  {
    word: "platform",
    sound: "/ˈplæt.fɔːrm/",
    meaning: "站台",
    sentence: "Which platform does the train leave from?",
    scene: "交通",
  },
  ...extraTravelWords,
  ...travelPracticalWords,
];
const emptyWord: TravelWord = { word: "", meaning: "", sentence: "", scene: "自定义", sound: "" };
const wordKey = (word: string) => word.trim().toLowerCase().replace(/\s+/g, " ");
const reading =
  "Check-in starts at 3 p.m. Please bring your passport and booking confirmation. Breakfast is served from 7 to 10 a.m. If you arrive late, please contact the front desk.";

export default function Travel() {
  const location = useLocation();
  const params = new URLSearchParams(location.search);
  const [tab, setTab] = useState(params.has("quiz") ? "quiz" : "journey");
  const topic = params.get("topic");
  const { mission, update } = useMission("travel");
  const { api, base, workspaceId } = useSpace();
  const cache = useQueryClient();
  const quizResults = useQuery({
    queryKey: ["travel-quiz", workspaceId],
    queryFn: async () => (await api.get<QuizRecord[]>(`${base}/travel/quiz-results`)).data,
    retry: false,
  });
  const syncQuiz = useMutation({
    scope: { id: `travel-quiz:${workspaceId}` },
    mutationFn: ({ id, at, answers }: QuizRecord) => api.post(`${base}/travel/quiz-results`, { id, at, answers }),
    onSuccess: () => {
      void cache.invalidateQueries({ queryKey: ["travel-quiz", workspaceId] });
      void cache.invalidateQueries({ queryKey: ["learning-review-queue", workspaceId] });
    },
  });
  const [scene, setScene] = useState(0);
  const [transcript, setTranscript] = useState(false);
  const [suggestions, setSuggestions] = useState(false);
  const [word, setWord] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [onlyReview, setOnlyReview] = useState(false);
  const [speechMessage, setSpeechMessage] = useState("");
  const [recording, setRecording] = useState(false);
  const [recordPending, setRecordPending] = useState(false);
  const [audioUrl, setAudioUrl] = useState("");
  const [week, setWeek] = useState("travel");
  const [readChecked, setReadChecked] = useState(false);
  const [wordScene, setWordScene] = useState("");
  const [wordQuery, setWordQuery] = useState("");
  const [personalOnly, setPersonalOnly] = useState(false);
  const [wordDraft, setWordDraft] = useState(emptyWord);
  const [editingWord, setEditingWord] = useState("");
  const [vocabMessage, setVocabMessage] = useState("");
  const [screen, setScreen] = useState(0);
  const [screenAnswer, setScreenAnswer] = useState<number>();
  const [showScript, setShowScript] = useState(false);
  const [dictation, setDictation] = useState("");
  const [clip, setClip] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const recordingTab = useRef("");
  const stream = useRef<MediaStream | null>(null);
  const mounted = useRef(true);
  const current = scenes[scene];
  const personal = mission.personalVocabulary || [];
  const vocab = [...builtInVocabulary, ...personal];
  const wordSchedule = loadSchedule(mission.drafts["word-srs"]);
  const dueWords = vocab.filter(item => wordSchedule[item.word] && isDue(wordSchedule[item.word])).length;
  const visibleWords = (personalOnly ? personal : vocab).filter(v =>
    (!wordScene || v.scene === wordScene) &&
    [v.word, v.meaning, v.sentence].some(value => value.toLowerCase().includes(wordQuery.trim().toLowerCase())));
  const pool = visibleWords.filter(v => !onlyReview ||
    !mission.reviewed.includes(v.word) || isDue(wordSchedule[v.word]));
  const card = pool[word % Math.max(1, pool.length)];
  const localQuizHistory = parseQuizHistory(mission.drafts["quiz-history"]);
  const quizHistory = [...new Map([
    ...localQuizHistory, ...(Array.isArray(quizResults.data) ? quizResults.data : []),
  ].map(item => [item.id ?? item.at, item])).values()]
    .sort((a, b) => Date.parse(b.at) - Date.parse(a.at)).slice(0, 10);
  const quizBest = quizHistory.reduce(
    (best, item) => item.total ? Math.max(best, item.correct / item.total) : best,
    0,
  );
  const sceneDrafts = scenes.filter(item => mission.drafts[`scene-${item.id}`]?.trim()).length;
  const weeklyLog = mission.drafts[`weekly-${week}`]?.trim() || "";
  const masteredWords = mission.reviewed.filter(item => vocab.some(word => word.word === item)).length;
  const progressValue =
    (sceneDrafts / scenes.length) * 0.3 +
    (vocab.length ? masteredWords / vocab.length : 0) * 0.3 +
    Math.min(1, quizHistory.length) * 0.25 +
    (weeklyLog ? 1 : 0) * 0.15;
  const loopSteps: LoopStep[] = [
    {
      id: "journey", label: "总览", hint: "今天先练哪一步",
      done: sceneDrafts > 0 || quizHistory.length > 0,
      detail: `${sceneDrafts}/${scenes.length} 个场景练过`,
    },
    {
      id: "map", label: "知识地图", hint: "场景、功能与表达",
      done: sceneDrafts > 0,
      detail: `${scenes.length} 个场景 · ${vocab.length} 张词卡`,
    },
    {
      id: "speaking", label: "练习", hint: "听懂、回答、校对",
      done: sceneDrafts > 0,
      detail: sceneDrafts ? `${sceneDrafts} 个场景已写回答` : "还没有开始",
    },
    {
      id: "quiz", label: "模拟", hint: "10 题限时自测",
      done: quizHistory.length > 0,
      detail: quizHistory.length ? `${quizHistory.length} 次 · 最佳 ${Math.round(quizBest * 100)}%` : "还没有自测",
    },
    {
      id: "words", label: "记忆卡", hint: "翻卡与间隔复习",
      done: masteredWords > 0,
      detail: `${masteredWords}/${vocab.length} 已自评掌握`,
    },
    {
      id: "review", label: "复盘", hint: "薄弱词与下一轮",
      done: !!weeklyLog,
      detail: weeklyLog ? "已写本周复盘" : "还没有复盘记录",
    },
  ];
  const nextAction = !sceneDrafts
    ? {
        title: "先完成一个真实场景",
        detail: "先听对方问什么，再写下你会怎么答。说错没关系，先让表达发生。",
        label: "开始场景练习",
        action: () => setTab("speaking"),
      }
    : masteredWords < vocab.length
      ? {
          title: "把新词变成能想起来的词",
          detail: `还有 ${vocab.length - masteredWords} 张词卡没有自评掌握。先回忆，再翻面，只标记真实掌握的词。`,
          label: "打开记忆卡",
          action: () => { resetWordIndex(); setTab("words"); },
        }
      : !quizHistory.length
        ? {
            title: "用 10 道题检验能不能用出来",
            detail: "覆盖入境、酒店、点餐、问路和阅读。交卷后按错题回到对应场景。",
            label: "开始自测",
            action: () => setTab("quiz"),
          }
        : {
            title: "复盘薄弱词，安排下一轮",
            detail: quizHistory[0]?.weak.length
              ? `上次自测有 ${quizHistory[0].weak.length} 个薄弱点。把它们写成下一次的练习。`
              : "记录本周新学会的表达和仍听不懂的内容。",
            label: "打开复盘",
            action: () => setTab("review"),
          };

  function resetWordIndex() {
    setWord(0);
    setFlipped(false);
  }
  function gradeWord(grade: "again" | "hard" | "good" | "easy") {
    if (!card) return;
    const next = { ...wordSchedule, [card.word]: scheduleCard(wordSchedule[card.word], grade) };
    const mastered = grade === "good" || grade === "easy";
    update("travel", {
      drafts: { ...mission.drafts, "word-srs": JSON.stringify(next) },
      reviewed: mastered
        ? [...new Set([...mission.reviewed, card.word])]
        : mission.reviewed.filter(item => item !== card.word),
    });
    if (!onlyReview) setWord(word + 1);
    setFlipped(false);
  }
  function saveWord() {
    const entry = {
      ...wordDraft, word: wordDraft.word.trim(), meaning: wordDraft.meaning.trim(),
      sentence: wordDraft.sentence.trim(), scene: wordDraft.scene.trim(),
    };
    if (!entry.word || !entry.meaning || !entry.sentence || !entry.scene) {
      setVocabMessage("请填写英文、中文释义、英文例句和场景。");
      return;
    }
    if (vocab.some(item => item.word !== editingWord && wordKey(item.word) === wordKey(entry.word))) {
      setVocabMessage("词库里已有这个单词或短语。");
      return;
    }
    if (!editingWord && personal.length >= 500) {
      setVocabMessage("个人词卡已达 500 条。");
      return;
    }
    update("travel", {
      personalVocabulary: editingWord
        ? personal.map(item => item.word === editingWord ? entry : item)
        : [...personal, entry],
      reviewed: mission.reviewed.map(item => item === editingWord ? entry.word : item),
    });
    setWordDraft(emptyWord);
    setEditingWord("");
    resetWordIndex();
    setVocabMessage("已保存到本机词库。");
  }
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (recorder.current?.state === "recording") recorder.current.stop();
      stream.current?.getTracks().forEach((track) => track.stop());
      window.speechSynthesis?.cancel();
    };
  }, []);
  useEffect(() => {
    if (tab !== recordingTab.current && recorder.current?.state === "recording")
      recorder.current.stop();
  }, [tab, recording]);
  useEffect(
    () => () => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    },
    [audioUrl],
  );
  useEffect(() => () => { if (clip) URL.revokeObjectURL(clip); }, [clip]);
  function speak(text: string, rate = 0.85) {
    if (!("speechSynthesis" in window)) {
      setSpeechMessage("此浏览器不支持朗读，可打开外部听力资源练习。");
      return;
    }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "en-US";
    const americanVoice = window.speechSynthesis.getVoices().find(voice => voice.lang.toLowerCase() === "en-us");
    if (americanVoice) utterance.voice = americanVoice;
    utterance.rate = rate;
    utterance.onerror = () =>
      setSpeechMessage(
        "朗读未能播放，请检查浏览器语音支持，或使用外部音视频资源。",
      );
    setSpeechMessage("浏览器示范朗读 · 非真人原声，不进行发音评分");
    window.speechSynthesis.speak(utterance);
  }
  async function record() {
    if (recording) {
      recorder.current?.stop();
      return;
    }
    if (
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      setSpeechMessage(
        "此浏览器不支持本地录音，请使用 HTTPS 或 localhost，或先完成文本练习。",
      );
      return;
    }
    setRecordPending(true);
    try {
      const media = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mounted.current) {
        media.getTracks().forEach((track) => track.stop());
        return;
      }
      stream.current = media;
      const instance = new MediaRecorder(media);
      recordingTab.current = tab;
      recorder.current = instance;
      const chunks: BlobPart[] = [];
      instance.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data);
      };
      instance.onstop = () => {
        media.getTracks().forEach((track) => track.stop());
        if (mounted.current) {
          setAudioUrl(
            URL.createObjectURL(new Blob(chunks, { type: instance.mimeType })),
          );
          setRecording(false);
        }
      };
      instance.start();
      setRecording(true);
      setSpeechMessage(
        "录音仅用于本机回听，未上传。语音转写与 AI 纠音尚未接入。",
      );
    } catch {
      stream.current?.getTracks().forEach((track) => track.stop());
      setSpeechMessage("无法使用麦克风，请检查权限，也可以继续文本练习。");
    } finally {
      if (mounted.current) setRecordPending(false);
    }
  }
  return (
    <Workspace
      kind="travel"
      tab={tab}
      setTab={setTab}
      subnav={
        <LoopNav steps={loopSteps} active={["screen", "weekly"].includes(tab) ? "" : tab}
          onSelect={(id) => { setTab(id); window.scrollTo({ top: 0, behavior: "smooth" }); }}
          note="场景 → 知识地图 → 练习 → 自测 → 记忆卡 → 复盘" />
      }
      tabs={[
        ["journey", "学习总览"],
        ["map", "知识地图"],
        ["speaking", "场景练习"],
        ["source", "听力生词"],
        ["quiz", "自测模拟"],
        ["words", "记忆卡"],
        ["review", "学习复盘"],
        ["screen", "影视听力"],
        ["weekly", "英语周刊"],
      ]}
    >
      <TravelCloud />
      {tab === "screen" && <Panel title="影视听力">
        <div className="mission-stack">
          <label>选择片段<select value={screen} onChange={event => {
            window.speechSynthesis?.cancel();
            setScreen(Number(event.target.value));
            setScreenAnswer(undefined);
            setShowScript(false);
            setDictation("");
          }}>{screenScenes.map((item, index) => <option key={item.title} value={index}>{item.title}</option>)}</select></label>
          <p>内置片段为原创剧情对话，使用浏览器朗读。</p>
          <div className="mission-action-row">
            <Button onClick={() => speak(screenScenes[screen].lines.join(" "), 1)}>播放片段</Button>
            <Button variant="outline" onClick={() => speak(screenScenes[screen].lines.join(" "), 0.75)}>慢速播放</Button>
          </div>
          <fieldset className="mission-stack">
            <legend>{screenScenes[screen].question}</legend>
            {screenScenes[screen].options.map((option, index) => <label key={option}>
              <input type="radio" name="screen-answer" checked={screenAnswer === index}
                onChange={() => setScreenAnswer(index)} /> {option}
            </label>)}
          </fieldset>
          {screenAnswer !== undefined && <p role="status">{screenAnswer === screenScenes[screen].answer ? "回答正确。" : "再听一次，留意对话里的关键信息。"}</p>}
          <label>听写<textarea rows={4} value={dictation} onChange={event => setDictation(event.target.value)} /></label>
          <VoiceInput key={screen} language="en-US" label="用英语跟读并转成文字" disabled={false}
            unavailable="当前浏览器无法语音识别，可手动填写听写。"
            onText={setDictation} />
          <small className="mission-muted">主动点击后使用浏览器语音识别，音频可能由浏览器供应商处理。</small>
          <Button variant="outline" aria-expanded={showScript} onClick={() => setShowScript(!showScript)}>
            {showScript ? "隐藏台词" : "查看台词并逐句跟读"}
          </Button>
          {showScript && <ol className="mission-stack">{screenScenes[screen].lines.map((line, index) =>
            <li key={line}><p>{index % 2 === 0 ? "A" : "B"}: {line}</p>
              <Button variant="outline" onClick={() => speak(line)}>播放本句</Button></li>)}</ol>}
          <details className="mission-details">
            <summary>使用自己的电影或美剧片段</summary>
            <label>选择本机音视频<input type="file" accept="audio/*,video/*" onChange={event => {
              const file = event.target.files?.[0];
              setClip(file ? URL.createObjectURL(file) : "");
            }} /></label>
            {clip && <video src={clip} controls preload="metadata" style={{ width: "100%", maxHeight: "360px" }} />}
            <p>片段在浏览器内播放，可用上面的听写框记下台词。</p>
          </details>
        </div>
      </Panel>}
      {tab === "journey" && (
        <div className="mission-stack">
          <LoopOverview
            progress={progressValue}
            next={nextAction}
            steps={loopSteps}
            onStep={(id) => { setTab(id); window.scrollTo({ top: 0, behavior: "smooth" }); }}
            stats={[
              { label: "场景练习", value: `${sceneDrafts}/${scenes.length}`, note: "每个场景先听后说" },
              { label: "记忆卡", value: `${masteredWords}`, note: `共 ${vocab.length} 张` },
              { label: "自测最佳", value: quizHistory.length ? `${Math.round(quizBest * 100)}%` : "未开始", note: `${quizHistory.length} 次记录` },
              { label: "本周复盘", value: weeklyLog ? "已写" : "未写", note: "记录卡点与下一步" },
            ]}
          >
            <QuickAsk
              title="英语学习助手"
              context={[
                "英语学习场景：机场入境、酒店入住、餐厅点单、问路求助。",
                `已练场景：${scenes.filter(item => mission.drafts[`scene-${item.id}`]?.trim()).map(item => item.label).join("、") || "暂无"}`,
                `已掌握词卡：${masteredWords}/${vocab.length}`,
                `最近自测：${quizHistory[0] ? `${quizHistory[0].correct}/${quizHistory[0].total}` : "暂无"}`,
              ].join("\n")}
              prompts={[
                { label: "改得更自然", text: "请把我的英文回答改得更自然、更礼貌，只改必要的地方，并解释为什么。先用一句话问我当时想表达什么。" },
                { label: "情景对话", text: "你是酒店前台。用简单美式英语和我完成一次入住对话。每次只说一句，等我回答后再继续；最后总结我卡住的表达。" },
                { label: "讲解一个表达", text: "解释 Could I…, please? 和 Can I…? 在礼貌程度和使用场景上的区别，各给两个旅行例句。" },
                { label: "纠音教练", text: "给我 3 个旅行高频句，逐句标出重读和连读位置，并告诉我怎么用浏览器朗读功能跟读。不要假装能听我的录音。" },
              ]}
            />
          </LoopOverview>
          <button type="button" className="mission-entry-link" onClick={() => setTab("source")}>
            <span>
              <strong>有听力、链接或文章？生成自己的生词卡</strong>
              <small>AI 从原文提取词汇并校验；背完后回到这段听力重听</small>
            </span>
            <ArrowRight size={18} />
          </button>
          <div className="mission-travel-hero">
            <div>
              <span className="mission-pill">
                <Plane size={13} />
                NEXT STOP · YOUR NEXT ADVENTURE
              </span>
              <h2>
                下一次旅行，
                <br />
                多一点开口的底气。
              </h2>
              <p>
                从入境第一句，到酒店、点餐和问路。每天用 20
                分钟，练习真正会用到的英语。
              </p>
              <Button onClick={() => setTab("speaking")}>
                开始一段旅行对话
                <ArrowRight />
              </Button>
            </div>
            <div className="mission-travel-ticket">
              <span>YOUR LEARNING BOARDING PASS</span>
              <div>
                <strong>HELLO</strong>
                <Plane size={24} />
                <strong>WORLD</strong>
              </div>
              <hr />
              <p>
                计划出发 <b>{mission.target}</b>
              </p>
              <p>
                目的地{" "}
                <b>{mission.brief ? "已填写旅行需求" : "等待你的下一站"}</b>
              </p>
              <div className="mission-ticket-lines" />
            </div>
          </div>
          <Panel
            title="按真实场景，学习实用英语"
            eyebrow="LISTEN → SPEAK → READ → RECALL"
          >
            <Journey kind="travel" />
            <p className="mission-muted mt-4">
              当前训练主题是旅行场景；同一套「场景 → 练习 → 自测 → 记忆卡 → 复盘」会继续扩展到职场与日常英语。
            </p>
          </Panel>
          <div className="mission-three-col">
            {[
              [Headphones, "先听懂", "听一句场景提问，再看原文与含义。"],
              [Mic, "再开口", "录下自己的回答，回听并对照示例表达。"],
              [BookOpen, "读与记", "用入住通知、菜单和单词卡建立语境。"],
            ].map(([Icon, title, text]) => {
              const I = Icon as typeof Headphones;
              return (
                <Panel key={String(title)}>
                  <I size={22} className="text-primary" />
                  <h3 className="mt-4 font-semibold">{String(title)}</h3>
                  <p className="mission-muted mt-2">{String(text)}</p>
                </Panel>
              );
            })}
          </div>
        </div>
      )}
      {tab === "map" && (
        <div className="mission-stack">
          <Panel eyebrow="KNOWLEDGE MAP" title="把场景、功能和表达连起来">
            <p className="mission-muted">
              先看整体，再挑一个分支深入。点击表达会跳到记忆卡，点击场景会进入听说练习。
            </p>
            <div className="loop-map">
              <div className="loop-map-head">
                <span className="loop-map-root"><Network size={14} /> 英语学习</span>
                <small>4 个真实场景 · {vocab.length} 张词卡 · 1 组阅读</small>
              </div>
              <div className="loop-map-branches">
                {scenes.map((item, index) => (
                  <section className="loop-map-branch" key={item.id}>
                    <h4>{item.label}</h4>
                    <ul>
                      <li><button type="button" onClick={() => { setScene(index); setTab("speaking"); }}>场景对话：{item.cue}</button></li>
                      <li><small>{item.translation}</small></li>
                      {item.words.map(word => (
                        <li key={word}>
                          <button type="button" onClick={() => { setWordQuery(word); setPersonalOnly(false); setTab("words"); }}>{word}</button>
                        </li>
                      ))}
                    </ul>
                  </section>
                ))}
                <section className="loop-map-branch">
                  <h4>功能表达</h4>
                  <ul>
                    <li><button type="button" onClick={() => { setScene(3); setTab("speaking"); }}>礼貌请求 · Could I…, please?</button></li>
                    <li><button type="button" onClick={() => { setScene(3); setTab("speaking"); }}>请求放慢 · Could you speak more slowly?</button></li>
                    <li><button type="button" onClick={() => { setScene(2); setTab("speaking"); }}>说明限制 · I have a peanut allergy.</button></li>
                    <li><button type="button" onClick={() => { setScene(1); setTab("speaking"); }}>确认预订 · under the name…</button></li>
                  </ul>
                </section>
                <section className="loop-map-branch">
                  <h4>高频词与阅读</h4>
                  <ul>
                    {builtInVocabulary.slice(0, 6).map(item => (
                      <li key={item.word}>
                        <button type="button" onClick={() => { setWordQuery(item.word); setPersonalOnly(false); setTab("words"); }}>
                          {item.word} · {item.meaning}
                        </button>
                      </li>
                    ))}
                    <li><button type="button" onClick={() => setTab("weekly")}>酒店入住提示 · 阅读理解</button></li>
                  </ul>
                </section>
              </div>
            </div>
          </Panel>
          {scenes.map((item, index) => (
            <Panel key={item.id} eyebrow={`SCENE ${index + 1} · ${item.label}`} title={item.cue}>
              <p className="mission-muted">{item.translation} · 练习任务：{item.task}</p>
              <div className="mission-note">
                <strong>示范回答</strong>
                <p>{item.sample}</p>
                <button type="button" className="mission-map-relation" onClick={() => speak(item.sample)}>听示范</button>
                <button type="button" className="mission-map-relation" onClick={() => { setScene(index); setTab("speaking"); }}>去练习这个场景</button>
                <button type="button" className="mission-map-relation" onClick={() => { setWordQuery(item.words[0]); setPersonalOnly(false); setTab("words"); }}>看关键词卡</button>
              </div>
              <p className="mission-muted">表达要点：{item.note}</p>
              <ul className="mission-loop-list">
                {item.analysis.map((line, i) => (
                  <li key={i}><span>{String(i + 1).padStart(2, "0")}</span>{line}</li>
                ))}
              </ul>
            </Panel>
          ))}
        </div>
      )}
      {tab === "speaking" && (
        <div className="mission-stack">
          <div className="mission-segmented">
            {scenes.map((s, i) => (
              <button
                key={s.id}
                aria-pressed={scene === i}
                disabled={recording || recordPending}
                onClick={() => {
                  setAudioUrl("");
                  setScene(i);
                  setTranscript(false);
                  setSuggestions(false);
                }}
              >
                {s.label}
              </button>
            ))}
          </div>
          <div className="mission-two-col">
            <Panel eyebrow="LISTEN FIRST" title={`${current.label} · 先听一句`}>
              <div className="mission-listening-card">
                <Headphones size={34} />
                <p>先不看字幕，试着听懂对方的问题。</p>
                <Button onClick={() => speak(current.cue)}>
                  <Volume2 />
                  听场景提问
                </Button>
                <Button
                  variant="ghost"
                  onClick={() => setTranscript(!transcript)}
                >
                  {transcript ? "收起原文" : "查看原文与含义"}
                </Button>
                {transcript && (
                  <div className="mission-transcript">
                    <strong>{current.cue}</strong>
                    <span>{current.translation}</span>
                  </div>
                )}
              </div>
              <p className="mission-note mt-4">练习任务：{current.task}</p>
              <details className="mission-details">
                <summary>本场景知识点解析</summary>
                <ul className="mission-loop-list">
                  {current.analysis.map((line, i) => (
                    <li key={i}><span>{String(i + 1).padStart(2, "0")}</span>{line}</li>
                  ))}
                </ul>
              </details>
            </Panel>
            <Panel eyebrow="YOUR TURN" title="轮到你回答了">
              <Draft
                kind="travel"
                name={`scene-${current.id}`}
                label="先写下你会怎么说"
                rows={4}
                placeholder="Try answering in English…"
              />
              <div className="mission-action-row mt-4">
                <VoiceInput key={current.id} language="en-US" label="英语语音作答" disabled={recording || recordPending}
                  unavailable="当前浏览器无法语音识别，可键入答案或录音回听。"
                  onText={text => update("travel", { drafts: { ...mission.drafts, [`scene-${current.id}`]: text } })} />
                <Button
                  variant={recording ? "secondary" : "outline"}
                  onClick={record}
                  disabled={recordPending}
                >
                  {recording ? <Pause /> : <Mic />}
                  {recording ? "结束录音" : "录音并回听"}
                </Button>
                <Button
                  disabled={!mission.drafts[`scene-${current.id}`]?.trim()}
                  onClick={() => setSuggestions(true)}
                >
                  查看表达建议
                  <ArrowRight />
                </Button>
              </div>
              <small className="mission-muted">英语语音作答会调用浏览器的识别服务，只把转写文本填入草稿。</small>
              {recording && (
                <p role="status" className="mission-recording mt-3">
                  ● 正在录音，点击结束后可在本机回听
                </p>
              )}
              {audioUrl && (
                <audio className="mt-4 w-full" controls src={audioUrl}>
                  浏览器不支持音频回放。
                </audio>
              )}
              <ExpressionCoach
                key={current.id}
                scene={current.id}
                context={current.task}
                answer={mission.drafts[`scene-${current.id}`] || ""}
              />
              {suggestions && (
                <div className="mission-expression-feedback">
                  <span className="mission-pill">
                    固定表达参考 · 非 AI 纠音
                  </span>
                  <h3>{current.sample}</h3>
                  <p>{current.note}</p>
                  {/\bi want\b/i.test(
                    mission.drafts[`scene-${current.id}`] || "",
                  ) && (
                    <p>
                      礼貌表达提示：可根据语境考虑 Could I…? / Could
                      you…?，不代表原句在所有语境下都错误。
                    </p>
                  )}
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => speak(current.sample)}
                  >
                    <Volume2 />
                    听示例回答
                  </Button>
                </div>
              )}
              <p className="mission-note mt-4">
                已支持本机录音、参考表达与上方的 AI 文字校对。发音评估和实时语音对话仍待接入。
              </p>
            </Panel>
          </div>
        </div>
      )}
      {tab === "words" && (
        <>
        <Panel title="按场景查词和练句"
          action={<Button variant="outline" size="sm" onClick={() => setTab("source")}>从素材生成生词</Button>}>
          <DkVocabulary speak={speak} recording={recording || recordPending} onNavigate={() => setAudioUrl("")}
            practice={<>
              <Button variant="outline" disabled={recordPending} onClick={() => void record()}>
                {recording ? "停止录音" : "跟读录音"}
              </Button>
              {audioUrl && <audio controls src={audioUrl} aria-label="跟读录音回放" />}
              {speechMessage && <p role="status">{speechMessage}</p>}
            </>} />
          <details className="mission-details" open={editingWord ? true : undefined}>
            <summary>添加个人词汇卡</summary>
            <form className="mission-form" onSubmit={event => { event.preventDefault(); saveWord(); }}>
              <label>单词或短语<input required maxLength={100} value={wordDraft.word}
                onChange={event => setWordDraft({ ...wordDraft, word: event.target.value })} /></label>
              <label>中文释义<input required maxLength={160} value={wordDraft.meaning}
                onChange={event => setWordDraft({ ...wordDraft, meaning: event.target.value })} /></label>
              <label>英文例句<textarea required rows={2} maxLength={300} value={wordDraft.sentence}
                onChange={event => setWordDraft({ ...wordDraft, sentence: event.target.value })} /></label>
              <label>词卡场景<input required maxLength={40} value={wordDraft.scene}
                onChange={event => setWordDraft({ ...wordDraft, scene: event.target.value })} /></label>
              <Button type="submit">{editingWord ? "保存修改" : "加入词库"}</Button>
            </form>
            {vocabMessage && <p role="status">{vocabMessage}</p>}
          </details>
          <label>搜索词汇<input value={wordQuery} onChange={event => { setWordQuery(event.target.value); resetWordIndex(); }} /></label>
          <label><input type="checkbox" checked={personalOnly} onChange={event => { setPersonalOnly(event.target.checked); resetWordIndex(); }} />只看个人词汇</label>
          <label>场景<select value={wordScene} onChange={event => { setWordScene(event.target.value); setWord(0); setFlipped(false); }}>
            <option value="">全部场景</option>
            {[...new Set(vocab.map(item => item.scene))].map(scene => <option key={scene}>{scene}</option>)}
          </select></label>
          <details className="mission-details">
            <summary>浏览词汇与例句 · {visibleWords.length} 条</summary>
            <ul className="mission-stack">{visibleWords.map(item =>
              <li className="mission-stack" key={item.word}><strong>{item.word} · {item.meaning}</strong>
                <p>{item.sentence}</p><div className="mission-action-row">
                  <Button variant="outline" onClick={() => speak(item.sentence)}>朗读例句</Button>
                  {personal.includes(item) && <Button variant="outline" onClick={() => {
                    setWordDraft(item); setEditingWord(item.word); setVocabMessage("");
                  }}>编辑词卡</Button>}
                </div></li>)}</ul>
          </details>
          <details className="mission-details">
            <summary>旅行词汇参考资料</summary>
            <p><a href="https://dk.com/blogs/general/travel-english-vocabulary-practise-downloadable-efl-sheet" target="_blank" rel="noreferrer">DK 旅行英语练习单</a></p>
            <p><a href="https://learnenglish.britishcouncil.org/free-resources/vocabulary/a1-a2" target="_blank" rel="noreferrer">British Council A1–A2 词汇练习</a></p>
            <p><a href="https://learnenglish.britishcouncil.org/free-resources/vocabulary/b1-b2/air-travel" target="_blank" rel="noreferrer">British Council 航空旅行词汇</a></p>
          </details>
        </Panel>
        <div className="mission-two-col">
          <div id="english-word-card" className="min-w-0">
          <Panel
            eyebrow="SMALL WORDS, REAL SITUATIONS"
            title="在句子里，记住一个词"
            action={
              <span className="mission-pill">
                {
                  mission.reviewed.filter((w) =>
                    vocab.some((v) => v.word === w),
                  ).length
                }{" "}
                / {vocab.length} 已自评掌握
                {dueWords > 0 ? ` · ${dueWords} 张到期` : ""}
              </span>
            }
          >
            <label className="mission-inline-checkbox">
              <input
                type="checkbox"
                checked={onlyReview}
                onChange={(e) => {
                  setOnlyReview(e.target.checked);
                  setWord(0);
                  setFlipped(false);
                }}
              />
              只看待复习（含今日到期）
            </label>
            {card ? (
              <>
                <div className="mission-word-card">
                  <span>
                    {card.scene} · {(word % pool.length) + 1} / {pool.length} · {dueLabel(wordSchedule[card.word])}
                  </span>
                  <h3>{card.word}</h3>
                  <p>{card.sound}</p>
                  <Button
                    variant="ghost"
                    onClick={() => speak(card.word)}
                    aria-label="朗读当前单词"
                  >
                    <Volume2 />
                  </Button>
                  {flipped ? (
                    <div className="mission-word-answer">
                      <strong>{card.meaning}</strong>
                      <p>{card.sentence}</p>
                    </div>
                  ) : (
                    <Button variant="outline" onClick={() => setFlipped(true)}>
                      回忆后翻面
                    </Button>
                  )}
                </div>
                <div className="mission-action-row">
                  <Button variant="outline" onClick={() => gradeWord("again")}>
                    <RotateCcw />
                    需要再练
                  </Button>
                  <Button onClick={() => gradeWord("good")}>
                    <Check />
                    我能想起来
                  </Button>
                  <Button variant="outline" onClick={() => gradeWord("hard")}>有点模糊</Button>
                  <Button variant="secondary" onClick={() => gradeWord("easy")}>很熟练</Button>
                </div>
                <Button
                  className="mt-3"
                  variant="ghost"
                  onClick={() => {
                    setWord(word + 1);
                    setFlipped(false);
                  }}
                >
                  下一个词
                  <ArrowRight />
                </Button>
              </>
            ) : (
              <div className="mission-empty">
                <Check size={30} />
                <h3>这组词已全部自评掌握</h3>
                <p>可以关闭“只看待复习”再检查一次，或者继续场景练习。</p>
              </div>
            )}
          </Panel>
          </div>
          <Panel eyebrow="TAKE IT WITH YOU" title="我的随身表达清单">
            <p className="mission-muted mb-5">
              把自己最容易卡住的表达留下来，出发前再练一次。
            </p>
            <Draft
              kind="travel"
              name="phrasebook"
              label="我的旅行表达"
              rows={10}
              placeholder="Could you say that again, please?
Where is the nearest subway station?"
            />
            <p className="mission-note mt-4">
              本版是自评复习清单。间隔复习算法、到期提醒与学习历史后续接入。
            </p>
          </Panel>
        </div>
        </>
      )}
      <div hidden={tab !== "source"}>
        <EnglishSourceLab
          personalVocabulary={personal}
          speak={speak}
          onAddWords={(words, scene) => {
            const existingWords = new Set(personal.map(item => item.word.trim().toLowerCase()));
            const fresh = words.filter(item => !existingWords.has(item.word.trim().toLowerCase()));
            if (fresh.length) update("travel", { personalVocabulary: [...personal, ...fresh] });
            setWordScene(scene);
            setPersonalOnly(true);
            resetWordIndex();
          }}
          onOpenWords={(scene) => {
            setWordScene(scene);
            setPersonalOnly(true);
            resetWordIndex();
            setTab("words");
            window.setTimeout(() => {
              document.getElementById("english-word-card")?.scrollIntoView({ block: "start", behavior: "smooth" });
            }, 80);
          }}
        />
      </div>
      {tab === "quiz" && (
        <div className="mission-stack">
          <Panel eyebrow="10 QUESTIONS · MIXED" title="自测模拟">
            <p className="mission-muted">
              首轮覆盖入境、酒店、点餐、问路、词汇和阅读。后续优先练近三次的薄弱主题。
            </p>
            <EnglishQuiz
              speak={speak}
              speakMessage={speechMessage}
              history={quizHistory}
              focusTopic={topic}
              onSave={(record) => {
                update("travel", {
                  drafts: {
                    ...mission.drafts,
                    "quiz-history": JSON.stringify([record, ...quizHistory].slice(0, 10)),
                  },
                });
                syncQuiz.mutate(record);
              }}
            />
            {syncQuiz.isError && syncQuiz.variables && <p className="mission-muted">
              作答在本机，云端同步失败。
              <Button variant="outline" onClick={() => syncQuiz.mutate(syncQuiz.variables!)}>重试同步作答</Button>
            </p>}
          </Panel>
        </div>
      )}
      {tab === "review" && (
        <div className="mission-stack">
          <Panel eyebrow="REVIEW → NEXT ROUND" title="学习复盘">
            <div className="loop-stats">
              <div className="loop-stat"><strong>{sceneDrafts}/{scenes.length}</strong><span>场景已练</span><small>先听后说</small></div>
              <div className="loop-stat"><strong>{masteredWords}</strong><span>已掌握词卡</span><small>共 {vocab.length} 张</small></div>
              <div className="loop-stat"><strong>{quizHistory.length ? `${Math.round(quizBest * 100)}%` : "—"}</strong><span>自测最佳</span><small>{quizHistory.length} 次记录</small></div>
              <div className="loop-stat"><strong>{weeklyLog ? "已写" : "—"}</strong><span>本周复盘</span><small>记录卡点与下一步</small></div>
            </div>
            <div className="mission-two-col">
              <div>
                <h3 className="font-semibold">自测记录</h3>
                {!quizHistory.length && <p className="mission-muted">还没有自测记录。完成一次 10 题自测后，这里会显示得分和薄弱点。</p>}
                <div className="mission-list">
                  {quizHistory.map((item, index) => (
                    <div key={`${item.at}-${index}`} className="mission-note">
                      <strong>{item.correct}/{item.total} · {new Date(item.at).toLocaleString("zh-CN")}</strong>
                      {item.weak.length ? <p>待复习：{item.weak.join("、")}</p> : <p>全部答对，可以进入下一轮场景。</p>}
                      {!!item.answers?.length && <details>
                        <summary>查看逐题作答</summary>
                        <ol>{item.answers.map(answer => {
                          const question = quizQuestion(answer.id);
                          return question && <li key={answer.id}>
                            <strong>{question.prompt}</strong>
                            <p>作答 {question.options[answer.selected] ?? "未作答"} · {answer.correct ? "正确" : "需复习"}</p>
                            {!answer.correct && <p>{question.explain}</p>}
                          </li>;
                        })}</ol>
                      </details>}
                    </div>
                  ))}
                </div>
              </div>
              <div>
                <h3 className="font-semibold">还没掌握的词</h3>
                <p className="mission-muted">只列前 8 个。点词卡回到记忆卡，先回忆再看释义。</p>
                <div className="mission-list">
                  {vocab.filter(item => !mission.reviewed.includes(item.word)).slice(0, 8).map(item => (
                    <div key={item.word} className="mission-learning-task">
                      <div><strong>{item.word}</strong><span>{item.meaning} · {item.scene}</span></div>
                      <Button variant="outline" size="sm" onClick={() => { setWordQuery(item.word); setPersonalOnly(false); setTab("words"); }}>去复习</Button>
                    </div>
                  ))}
                  {!vocab.filter(item => !mission.reviewed.includes(item.word)).length && <p className="mission-muted">当前词卡都已自评掌握。</p>}
                </div>
              </div>
            </div>
            <label className="mission-draft mt-4">
              本轮复盘：新学会什么、还卡在哪里、下一轮练什么
              <textarea rows={5} maxLength={4000} value={mission.drafts["review-notes"] || ""}
                onChange={event => update("travel", { drafts: { ...mission.drafts, "review-notes": event.target.value } })}
                placeholder="例如：酒店入住能说完整句了；数字和早餐时间还反应不过来；下一轮重点练听时间。" />
            </label>
            <QuickAsk
              title="复盘教练"
              defaultOpen={false}
              context={[
                `英语学习进度：场景 ${sceneDrafts}/${scenes.length}，词卡 ${masteredWords}/${vocab.length}。`,
                `最近自测：${quizHistory[0] ? `${quizHistory[0].correct}/${quizHistory[0].total}，薄弱点 ${quizHistory[0].weak.join("、") || "无"}` : "暂无"}`,
                `我的复盘：${mission.drafts["review-notes"] || "暂无"}`,
              ].join("\n")}
              prompts={[
                { label: "安排下一轮 20 分钟", text: "根据我的英语学习进度，安排下一轮 20 分钟：复习哪些词、练哪个场景、如何自测。控制在 4 步以内。" },
                { label: "把卡点变成练习", text: "把我复盘里的卡点各变成一个具体练习，并给出判断“已经掌握”的标准。" },
                { label: "只练薄弱词", text: "从我最近自测的薄弱点里选 5 个表达，做一次中译英小测。先出题，等我回答后再批改。" },
              ]}
            />
          </Panel>
        </div>
      )}
      {tab === "weekly" && (
        <div className="mission-stack">
          <EnglishWeekly />
          <div className="mission-action-row">
            <div>
              <h2 className="text-xl font-semibold">
                给英语留一个固定的位置。
              </h2>
              <p className="mission-muted mt-2">
                实时内容与本地练习 · 编辑精选学习入口
              </p>
            </div>
            <select
              aria-label="周刊主题"
              value={week}
              onChange={(e) => setWeek(e.target.value)}
            >
              <option value="travel">旅行主题刊</option>
              <option value="work">工作表达主题刊</option>
            </select>
          </div>
          <div className="mission-weekly-banner">
            <div>
              <span className="mission-eyebrow">
                THE LITTLE ENGLISH LETTER · SAMPLE EDITION
              </span>
              <h2>
                {week === "travel"
                  ? "这一周，练习从容地出发。"
                  : "这一周，把想法说清楚。"}
              </h2>
              <p>
                {week === "travel"
                  ? "一个小场景、一段阅读、几个高频表达。让学习跟着真实需求走。"
                  : "从请求帮助到介绍方案，让英语连接你的工作与旅行。"}
              </p>
            </div>
            <BookOpen size={42} />
          </div>
          <div className="mission-three-col">
            {[
              {
                title: "本周听力",
                label: "A1—B1 · 按自己的水平选择",
                text: "前往 British Council 听力栏目，选择短对话和练习。",
                url: "https://learnenglish.britishcouncil.org/free-resources/listening",
                icon: Headphones,
              },
              {
                title: "情景视频",
                label: "对话视频与跟读练习",
                text: "前往 British Council 口语栏目，选择适合的情景视频。",
                url: "https://learnenglish.britishcouncil.org/free-resources/speaking",
                icon: Mic,
              },
              {
                title: "实用阅读",
                label: "短文与理解练习",
                text: "前往 British Council 阅读栏目，在语境中理解表达。",
                url: "https://learnenglish.britishcouncil.org/free-resources/reading",
                icon: BookOpen,
              },
            ].map(({ title, label, text, url, icon: Icon }) => (
              <Panel key={title}>
                <Icon className="text-primary" size={23} />
                <h3 className="mt-4 font-semibold">{title}</h3>
                <span className="mission-muted text-xs">{label}</span>
                <p className="mission-muted my-4">{text}</p>
                <a
                  className="mission-external"
                  target="_blank"
                  rel="noreferrer"
                  href={url}
                >
                  打开原站资源
                  <ArrowUpRight size={14} />
                </a>
              </Panel>
            ))}
          </div>
          <div className="mission-two-col">
            <Panel eyebrow="A LITTLE READING" title="读懂一张酒店入住提示">
              <span className="mission-pill">自编学习短文</span>
              <p className="mission-reading">{reading}</p>
              <Button variant="outline" onClick={() => speak(reading)}>
                <Volume2 />
                听短文
              </Button>
              <p className="mission-case-text">
                问题：几点可以入住？需要带什么？晚到时怎么办？
              </p>
              <Draft
                kind="travel"
                name="reading"
                label="我的阅读理解"
                rows={3}
              />
              <Button
                className="mt-4"
                variant="outline"
                disabled={!mission.drafts.reading?.trim()}
                onClick={() => setReadChecked(!readChecked)}
              >
                对照参考答案
              </Button>
              {readChecked && (
                <p className="mission-note mt-4">
                  下午 3
                  点开始入住；带护照和预订确认；晚到时联系前台。请结合短文逐项核对。
                </p>
              )}
            </Panel>
            <Panel
              eyebrow="YOUR WEEK, IN YOUR OWN WORDS"
              title="这周我终于会说了……"
            >
              <Draft
                kind="travel"
                name={`weekly-${week}`}
                label="本周表达与回顾"
                rows={8}
                placeholder="我新学会的一句话、仍听不懂的内容、下周最想练的场景……"
              />
              <div className="mission-note mt-4">
                上方可更新官方英语音频；这里保留精选阅读与视频入口。按水平推荐、内容联动词汇和场景练习仍待开发。
              </div>
            </Panel>
          </div>
        </div>
      )}
      {speechMessage && (
        <div role="status" className="mission-notice mt-5">
          {speechMessage}
        </div>
      )}
    </Workspace>
  );
}

function EnglishQuiz({
  speak,
  speakMessage,
  history,
  focusTopic,
  onSave,
}: {
  speak: (text: string, rate?: number) => void;
  speakMessage: string;
  history: QuizRecord[];
  focusTopic: string | null;
  onSave: (record: QuizRecord) => void;
}) {
  const [mode, setMode] = useState<"idle" | "running" | "done">("idle");
  const [quizQuestions, setQuizQuestions] = useState(() => buildQuiz(history, focusTopic));
  const [index, setIndex] = useState(0);
  const [selected, setSelected] = useState<number[]>(() => Array(QUIZ_LENGTH).fill(-1));
  const [deadline, setDeadline] = useState(0);
  const [remaining, setRemaining] = useState(0);
  const [result, setResult] = useState<QuizRecord>();
  const saved = useRef(false);
  const selectedRef = useRef(selected);
  selectedRef.current = selected;
  const onSaveRef = useRef(onSave);
  onSaveRef.current = onSave;
  const best = history.reduce((value, item) => item.total ? Math.max(value, item.correct / item.total) : value, 0);

  useEffect(() => {
    if (mode !== "running" || !deadline) return;
    const update = () => {
      const left = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
      setRemaining(left);
      if (left === 0) submit();
    };
    update();
    const timer = window.setInterval(update, 500);
    return () => window.clearInterval(timer);
  }, [mode, deadline]);

  function start() {
    setQuizQuestions(buildQuiz(history, focusTopic));
    setSelected(Array(QUIZ_LENGTH).fill(-1));
    setIndex(0);
    setResult(undefined);
    saved.current = false;
    setDeadline(Date.now() + 8 * 60_000);
    setMode("running");
  }

  function submit() {
    if (saved.current) return;
    saved.current = true;
    const correct = quizQuestions.filter((item, i) => selectedRef.current[i] === item.answer).length;
    const weak = quizQuestions.filter((item, i) => selectedRef.current[i] !== item.answer).map(item => item.tag);
    const record = {
      id: crypto.randomUUID(),
      at: new Date().toISOString(),
      correct,
      total: quizQuestions.length,
      weak: [...new Set(weak)],
      answers: quizQuestions.map((item, i) => ({
        id: item.id, tag: item.tag, selected: selectedRef.current[i],
        correct: selectedRef.current[i] === item.answer,
      })),
    };
    setResult(record);
    setMode("done");
    onSaveRef.current(record);
  }

  if (mode === "idle") {
    return <div className="quiz-runner">
      <div className="quiz-result">
        <div className="quiz-result-head">
          <div>
            <p className="loop-eyebrow">MIXED CHECK · 8 MINUTES</p>
            <h3>10 道题，看看能不能用出来</h3>
            <p className="mission-muted">{history[0]?.weak.length
              ? `这轮优先练上次薄弱主题：${history[0].weak.join("、")}。`
              : "交卷后看逐题解释，下一轮按薄弱主题调整选题。"}</p>
          </div>
          <div>
            <strong>{best ? `${Math.round(best * 100)}%` : "—"}</strong>
            <small className="mission-muted block">历史最佳</small>
          </div>
        </div>
        <div className="quiz-actions">
          <Button onClick={start}>开始 8 分钟自测</Button>
          <span className="mission-muted">共 {quizQuestions.length} 题 · 不是官方考试</span>
        </div>
      </div>
    </div>;
  }

  if (mode === "done" && result) {
    return <div className="quiz-runner">
      <div className="quiz-result">
        <div className="quiz-result-head">
          <div>
            <p className="loop-eyebrow">RESULT</p>
            <h3>得分 {result.correct} / {result.total}</h3>
            <p className="mission-muted">
              {result.correct === result.total
                ? "全部答对。可以回到场景练习，把表达说出来。"
                : `待复习：${result.weak.join("、")}。回到对应场景或记忆卡再练一次。`}
            </p>
          </div>
          <strong>{Math.round((result.correct / result.total) * 100)}%</strong>
        </div>
        <ol className="quiz-result-list">
          {quizQuestions.map((item, i) => (
            <li key={i}>
              <strong>{i + 1}. {selected[i] === item.answer ? "正确" : "需复习"} · {item.tag}</strong>
              <p>{item.prompt}</p>
              <p>你的选择：{selected[i] >= 0 ? item.options[selected[i]] : "未作答"}</p>
              <p>正确答案：{item.options[item.answer]}</p>
              <p className="mission-muted">{item.explain}</p>
            </li>
          ))}
        </ol>
        <div className="quiz-actions">
          <Button onClick={start}>再测一次</Button>
          <Button variant="outline" onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}>回到顶部</Button>
        </div>
      </div>
    </div>;
  }

  const item = quizQuestions[index];
  const answered = selected.filter(value => value >= 0).length;
  return <div className="quiz-runner">
    <div className="quiz-progress">
      <span>第 {index + 1} / {quizQuestions.length} 题</span>
      <div className="quiz-bar"><span style={{ width: `${((index + 1) / quizQuestions.length) * 100}%` }} /></div>
      <span>剩余 {Math.floor(remaining / 60)}:{String(remaining % 60).padStart(2, "0")}</span>
    </div>
    <div className="quiz-card">
      <span className="mission-pill">{item.tag}</span>
      <h3>{item.prompt}</h3>
      {item.audio && (
        <div className="quiz-actions">
          <Button variant="outline" size="sm" onClick={() => speak(item.audio!, 0.9)}>听英文原句</Button>
          <span className="mission-muted">{speakMessage}</span>
        </div>
      )}
      <div className="quiz-options" role="group" aria-label={`第 ${index + 1} 题选项`}>
        {item.options.map((option, optionIndex) => (
          <button key={option} type="button"
            className={selected[index] === optionIndex ? "selected" : ""}
            aria-pressed={selected[index] === optionIndex}
            onClick={() => setSelected(previous => previous.map((value, i) => i === index ? optionIndex : value))}>
            <span className="quiz-option-index">{String.fromCharCode(65 + optionIndex)}</span>
            {option}
          </button>
        ))}
      </div>
    </div>
    <div className="quiz-actions">
      <Button variant="outline" disabled={index === 0} onClick={() => setIndex(index - 1)}>上一题</Button>
      {index < quizQuestions.length - 1
        ? <Button onClick={() => setIndex(index + 1)}>下一题</Button>
        : <Button disabled={answered < quizQuestions.length} onClick={submit}>交卷并查看结果</Button>}
      <span className="mission-muted">已作答 {answered}/{quizQuestions.length}</span>
      <Button variant="ghost" onClick={submit}>提前交卷</Button>
    </div>
  </div>;
}
