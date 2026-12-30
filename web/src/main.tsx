import "@fontsource-variable/archivo/standard.css";
import "./style.css";
import { createRoot } from "react-dom/client";
import { ChallengePage } from "./Challenge";
import { FlightsPage } from "./Flights";
import { Demo } from "./Class";
import { Alarms, Challenges, Classes, Front, RolloutPage } from "./Front";
import { OrganizerPage } from "./Organizer";
import { NO_SERVER } from "./online";
import { flushAll } from "./store";
import { Link, usePath } from "./ui";

function App() {
  const [, section, id, day, item] = usePath().split("/");
  return <>
    <nav><Link to="/" className="logo">Relay</Link><span><Link to="/challenges">Challenges</Link><Link to="/flights">Flights</Link><Link to={NO_SERVER ? "/classes" : "/organize"}>Classes</Link></span></nav>
    {section === "c" && id ? <ChallengePage key={id} code={id.toUpperCase()} dayId={day} />
      : section === "organize" && !NO_SERVER ? <OrganizerPage challengeId={id || undefined} view={day} item={item} />
      : section === "demo" && NO_SERVER ? <Demo view={id} item={day} />
      : section === "classes" && NO_SERVER ? <Classes />
      : section === "rollout" && NO_SERVER ? <RolloutPage />
      : section === "challenges" ? <Challenges />
      : section === "alarms" ? <Alarms />
      : section === "flights" ? <FlightsPage flight={id || undefined} /> : <Front />}
  </>;
}

createRoot(document.getElementById("root")!).render(<App />);

addEventListener("online", flushAll);
document.addEventListener("visibilitychange", () => { if (!document.hidden) flushAll(); });
setInterval(flushAll, 20000); // "online" events are unreliable on weak connections
flushAll();
if (import.meta.env.PROD && "serviceWorker" in navigator) void navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`);
