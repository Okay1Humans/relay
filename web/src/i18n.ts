import { NO_SERVER } from "./online";

const en = {
  day: "Day", min: "min", by: "Run by", days: "days", join: "Join", nickname: "Nickname",
  nicknameHelp: "The organizer sees this. Use a nickname, not your full name.",
  joinNote: "No account needed. Your answers stay on this device and are sent to the organizer when you are online.",
  ended: "This challenge has ended. You can still read it.", check: "Check", right: "Right.", wrong: "Not yet. Try again.",
  hint: "Show a hint", yourAnswer: "Your answer", notNumber: "Type a number, such as 3.5.", goal: "Goal", to: "to",
  back: "All days", next: "Next", done: "Done", allDone: "You finished the whole challenge.",
  saved: "All answers sent", waiting: "Saved here, waiting to send", sending: "Sending", gone: "This device can no longer send to this challenge.",
  rejected: "answer(s) could not be accepted by the server.", solved: "solved", start: "Start", resume: "Continue",
  leave: "Leave and delete my data", leaveAsk: "Delete your nickname and all your answers, here and on the server? This cannot be undone.",
  leaveFail: "You need to be online to delete your data.", about: "About this pack", license: "License", authors: "By", adapted: "Adapted from",
  dayDone: "Day complete", stillOpen: "left on this day",
  sealed: "The rest appears once you have worked out the question above.",
  before: "Starting quiz", after: "Final quiz", questions: "questions", skip: "Skip the quiz",
  beforeIntro: "Find out where you stand before day 1. You get one try, and it is fine not to know: leave a question blank instead of guessing. You see the answers after the final quiz.",
  afterIntro: "Similar questions to the starting quiz, on the same topics. One try. Leave a question blank if you don't know.",
  noNotes: "Use pencil and paper, but no notes or calculator.",
  send: "Send my answers", blankAsk: "Questions left blank count as \"I don't know yet\". Blank:",
  beforeSaved: "Starting quiz saved. You will see your score after the final quiz.",
  youWent: "Correct answers, before and after", dontKnow: "I don't know yet", youSaid: "You answered", answerIs: "Answer",
};
type Strings = Record<keyof typeof en, string>;
const zh: Strings = {
  day: "第", min: "分钟", by: "组织者：", days: "天", join: "加入", nickname: "昵称",
  nicknameHelp: "组织者能看到。请用昵称，不要写全名。",
  joinNote: "不用注册。答案先存在这台设备上，联网后再发给组织者。",
  ended: "这个挑战已经结束，内容仍然可以看。", check: "提交", right: "答对了。", wrong: "还不对，再试一次。",
  hint: "看提示", yourAnswer: "你的答案", notNumber: "请输入数字，例如 3.5。", goal: "目标", to: "到",
  back: "全部日程", next: "下一天", done: "已完成", allDone: "你完成了整个挑战。",
  saved: "答案已全部发送", waiting: "已存在本机，等待发送", sending: "发送中", gone: "这台设备已无法向此挑战发送答案。",
  rejected: "个答案未被服务器接受。", solved: "已解决", start: "开始", resume: "继续",
  leave: "退出并删除我的数据", leaveAsk: "删除你的昵称和所有答案（本机和服务器）？删除后无法恢复。",
  leaveFail: "需要联网才能删除数据。", about: "关于这个挑战包", license: "许可", authors: "作者：", adapted: "改编自",
  dayDone: "今天完成了", stillOpen: "题未完成",
  sealed: "解出上面的问题后，后面的内容才会出现。",
  before: "起点小测", after: "结束小测", questions: "题", skip: "跳过小测",
  beforeIntro: "在第 1 天之前，先看看自己的起点。只能答一次，不会做也没关系：不确定就留空，不要猜。做完结束小测后才会公布答案。",
  afterIntro: "题目和起点小测类似，考的是同样的知识点。只能答一次，不会就留空。",
  noNotes: "可以用纸笔，请不要看笔记或用计算器。",
  send: "提交答案", blankAsk: "留空的题会记为“还不会”。留空题数：",
  beforeSaved: "起点小测已保存。完成结束小测后可以看到分数。",
  youWent: "答对题数：之前和之后", dontKnow: "还不会", youSaid: "你的答案", answerIs: "正确答案",
};
// Without a server nothing is sent and nobody else sees the answers, so these lines change.
const enAlone: Partial<Strings> = {
  joinNote: "No account, no sign-up. Your answers stay in this browser and nobody else sees them.", saved: "Saved in this browser",
  waiting: "Saved in this browser", sending: "Saved in this browser", by: "By", leave: "Delete my answers",
  leaveAsk: "Delete your answers from this browser? This cannot be undone.",
};
const zhAlone: Partial<Strings> = {
  joinNote: "不用注册。答案只保存在这个浏览器里，别人看不到。", saved: "已保存在此浏览器", waiting: "已保存在此浏览器", sending: "已保存在此浏览器",
  by: "作者：", leave: "删除我的答案", leaveAsk: "从这个浏览器中删除你的答案？删除后无法恢复。",
};
export const strings = (language: string): Strings =>
  language.startsWith("zh") ? { ...zh, ...(NO_SERVER ? zhAlone : {}) } : { ...en, ...(NO_SERVER ? enAlone : {}) };
export const dayLabel = (language: string, n: number) => (language.startsWith("zh") ? `第 ${n} 天` : `Day ${n}`);
export type { Strings };
