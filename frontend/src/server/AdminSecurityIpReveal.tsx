import { type FormEvent, useEffect, useRef, useState } from "react";
import { useLocale } from "./LocaleContext";
import { type AppLocale } from "./locale";
import { type AdminIpRevealReason, serverApi } from "./serverApi";

type Copy = [string, string, string, string, string, string, string, string];

const copy: Record<AppLocale, Copy> = {
  en: ["Client IP", "Reason", "Choose a reason", "Confirm attribution", "Contain abuse", "Validate mitigation", "Verify with key and reveal one IP", "Hide IP"],
  es: ["IP del cliente", "Motivo", "Elige un motivo", "Confirmar la atribución", "Contener un abuso", "Verificar una mitigación", "Verificar con la llave y mostrar una IP", "Ocultar IP"],
  gl: ["IP do cliente", "Motivo", "Escolle un motivo", "Confirmar a atribución", "Conter un abuso", "Verificar unha mitigación", "Verificar coa chave e amosar un IP", "Agochar IP"],
  pt: ["IP do cliente", "Motivo", "Escolha um motivo", "Confirmar a atribuição", "Conter um abuso", "Verificar uma mitigação", "Verificar com a chave e mostrar um IP", "Ocultar IP"],
  ca: ["IP del client", "Motiu", "Tria un motiu", "Confirma l’atribució", "Contén un abús", "Verifica una mitigació", "Verifica amb la clau i mostra una IP", "Amaga la IP"],
  it: ["IP del client", "Motivo", "Scegli un motivo", "Confermare l’attribuzione", "Contenere un abuso", "Verificare una mitigazione", "Verifica con la chiave e mostra un IP", "Nascondi IP"],
  fr: ["IP du client", "Motif", "Choisissez un motif", "Confirmer l’attribution", "Contenir un abus", "Vérifier une mesure d’atténuation", "Vérifier avec la clé et afficher une IP", "Masquer l’IP"],
  eu: ["Bezeroaren IPa", "Arrazoia", "Aukeratu arrazoia", "Berretsi egozpena", "Eutsi gehiegikeriari", "Egiaztatu arintze-neurria", "Egiaztatu gakoarekin eta erakutsi IP bat", "Ezkutatu IPa"],
  oc: ["IP deth client", "Motiu", "Triga un motiu", "Confirmar era atribucion", "Contier un abús", "Verificar ua mitigacion", "Verificar damb era clau e mostrar ua IP", "Amagar era IP"],
  zh: ["客户端 IP", "原因", "选择原因", "确认归属", "遏制滥用", "验证缓解措施", "使用通行密钥验证并显示一个 IP", "隐藏 IP"],
};

const reasons: AdminIpRevealReason[] = ["confirm_attribution", "contain_abuse", "validate_mitigation"];
const displayTime = 30_000;

type Props = {
  caseId: string;
  eventId: string;
  busy: boolean;
  run: (action: () => Promise<void>) => Promise<void>;
  verifyWithKey: () => Promise<void>;
};

export default function AdminSecurityIpReveal({ caseId, eventId, busy, run, verifyWithKey }: Props) {
  const { locale } = useLocale();
  const [ipLabel, reasonLabel, choose, attribution, abuse, mitigation, verify, hide] = copy[locale];
  const [reason, setReason] = useState<AdminIpRevealReason | "">("");
  const [address, setAddress] = useState<string | null>(null);
  const attempt = useRef(0);

  useEffect(() => {
    function hideWhenLeaving() {
      if (document.visibilityState === "hidden") {
        attempt.current += 1;
        setAddress(null);
      }
    }
    document.addEventListener("visibilitychange", hideWhenLeaving);
    return () => {
      attempt.current += 1;
      document.removeEventListener("visibilitychange", hideWhenLeaving);
    };
  }, []);

  useEffect(() => {
    if (!address) return;
    const timer = window.setTimeout(() => setAddress(null), displayTime);
    return () => window.clearTimeout(timer);
  }, [address]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!reason) return;
    const requested = ++attempt.current;
    setAddress(null);
    void run(async () => {
      await verifyWithKey();
      if (attempt.current !== requested || document.visibilityState === "hidden") return;
      const { client_ip } = await serverApi.revealAdminSecurityCaseIp(caseId, eventId, reason);
      if (attempt.current === requested && document.visibilityState === "visible") {
        setAddress(client_ip);
        setReason("");
      }
    });
  }

  return <form className="server-form" onSubmit={submit}>
    {address ? <div role="status">
      <p>{ipLabel} <bdi>{address}</bdi></p>
      <button type="button" onClick={() => setAddress(null)}>{hide}</button>
    </div> : <>
      <label className="server-field">{reasonLabel}
        <select required disabled={busy} value={reason} onChange={(event) => {
          setReason(reasons.find((item) => item === event.target.value) ?? "");
        }}>
          <option value="">{choose}</option>
          {[attribution, abuse, mitigation].map((label, index) =>
            <option key={reasons[index]} value={reasons[index]}>{label}</option>)}
        </select>
      </label>
      <button type="submit" disabled={busy || !reason}>{verify}</button>
    </>}
  </form>;
}
