import React, { useEffect, useRef, useState } from 'react';

interface Props {
  endsAt: number;
  serverNow: number;
  onExpire: () => void;
}

/** Compte à rebours calé sur l'horloge SERVEUR : `serverNow` (reçu avec l'état)
 *  donne le décalage local→serveur ; le chrono ne dérive pas avec la machine. */
export const SketchixTimer: React.FC<Props> = ({ endsAt, serverNow, onExpire }) => {
  // Le décalage local→serveur se calcule avec `Date.now()` : un appel impur
  // interdit pendant le rendu (react-hooks/purity). Le ref part à 0 et n'est
  // posé que dans l'effet ci-dessous — jamais lu pendant le rendu, ce que
  // `react-hooks/refs` interdit aussi.
  const offsetRef = useRef(0);
  useEffect(() => {
    offsetRef.current = serverNow - Date.now() / 1000;
  }, [serverNow]);
  const remaining = () => Math.max(0, Math.ceil(endsAt - (Date.now() / 1000 + offsetRef.current)));
  // État initial sans horloge locale ni ref : au tout premier rendu,
  // `endsAt - serverNow` est algébriquement égal à `remaining()` (le décalage
  // annule l'horloge locale captée au même instant) — donc pur, et l'effet
  // ci-dessous resynchronise aussitôt sur la valeur exacte.
  const [left, setLeft] = useState(() => Math.max(0, Math.ceil(endsAt - serverNow)));
  const fired = useRef(false);

  // `onExpire` dans un ref : la Room peut recréer ce callback (reconnexion
  // socket) sans que la manche change. Si l'effet ci-dessous en dépendait, une
  // nouvelle identité après expiration relancerait l'effet, réarmerait `fired`
  // et redéclencherait `onExpire` une seconde fois pour la même manche.
  const onExpireRef = useRef(onExpire);
  useEffect(() => {
    onExpireRef.current = onExpire;
  }, [onExpire]);

  useEffect(() => {
    fired.current = false;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- resynchronise l'affichage sur l'horloge serveur à chaque nouvelle fin de manche.
    setLeft(remaining());
    const id = setInterval(() => {
      const r = remaining();
      setLeft(r);
      if (r <= 0 && !fired.current) {
        fired.current = true;
        onExpireRef.current();
      }
    }, 250);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [endsAt]);

  const urgent = left <= 5;
  return (
    <div
      className={`font-manga text-5xl font-black tabular-nums ${urgent ? 'text-shu animate-pulse' : 'text-surface-text'}`}
      role="timer"
      aria-live="polite"
    >
      {left}
    </div>
  );
};
