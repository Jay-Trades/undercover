import { useEffect, useState } from "react";
import { ClaimView } from "./ClaimView";
import { Instructions } from "./Instructions";
import { Queue } from "./Queue";

function View({ hash }: Readonly<{ hash: string }>) {
  const claimId = /^#\/claims\/(.+)$/.exec(hash)?.[1];
  if (claimId) return <ClaimView key={claimId} claimId={claimId} />;
  if (hash === "#/instructions") return <Instructions />;
  return <Queue />;
}

export function App() {
  const [hash, setHash] = useState(window.location.hash);

  useEffect(() => {
    const onHashChange = () => {
      setHash(window.location.hash);
    };
    window.addEventListener("hashchange", onHashChange);
    return () => {
      window.removeEventListener("hashchange", onHashChange);
    };
  }, []);

  return (
    <>
      <header className="topbar">
        <a href="#/" className="brand">
          UnderCover
        </a>
        <span className="tagline">Claims desk</span>
        <nav>
          <a href="#/">Queue</a>
          <a href="#/instructions">Instructions</a>
        </nav>
      </header>
      <main>
        <View hash={hash} />
      </main>
    </>
  );
}
