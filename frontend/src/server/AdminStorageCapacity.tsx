import { useState } from "react";
import { useLocale } from "./LocaleContext";
import { type AppLocale, intlLocale } from "./locale";
import { type AdminStorageCapacity, serverApi } from "./serverApi";

type CapacityCopy = {
  title: string; open: string; refresh: string; quota: string; used: string; remaining: string;
};

const copy: Record<AppLocale, CapacityCopy> = {
  en: { title: "Platform storage quotas", open: "View storage quotas", refresh: "Refresh quotas", quota: "Total assigned quota", used: "Usage charged to quotas", remaining: "Quota remaining" },
  es: { title: "Cuotas de almacenamiento", open: "Ver cuotas de almacenamiento", refresh: "Actualizar cuotas", quota: "Cuota total asignada", used: "Uso contabilizado", remaining: "Cuota restante" },
  gl: { title: "Cotas de almacenamento", open: "Ver cotas de almacenamento", refresh: "Actualizar cotas", quota: "Cota total asignada", used: "Uso contabilizado", remaining: "Cota restante" },
  pt: { title: "Quotas de armazenamento", open: "Ver quotas de armazenamento", refresh: "Atualizar quotas", quota: "Quota total atribuída", used: "Utilização contabilizada", remaining: "Quota restante" },
  ca: { title: "Quotes d’emmagatzematge", open: "Mostra les quotes d’emmagatzematge", refresh: "Actualitza les quotes", quota: "Quota total assignada", used: "Ús comptabilitzat", remaining: "Quota restant" },
  it: { title: "Quote di archiviazione", open: "Mostra le quote di archiviazione", refresh: "Aggiorna le quote", quota: "Quota totale assegnata", used: "Utilizzo conteggiato", remaining: "Quota residua" },
  fr: { title: "Quotas de stockage", open: "Afficher les quotas de stockage", refresh: "Actualiser les quotas", quota: "Quota total attribué", used: "Utilisation comptabilisée", remaining: "Quota restant" },
  eu: { title: "Biltegiratze-kuotak", open: "Ikusi biltegiratze-kuotak", refresh: "Eguneratu kuotak", quota: "Esleitutako kuota osoa", used: "Zenbatutako erabilera", remaining: "Geratzen den kuota" },
  oc: { title: "Quòtes d’emmagazinatge", open: "Veir es quòtes d’emmagazinatge", refresh: "Actualizar es quòtes", quota: "Quòta totau assignada", used: "Usatge comptabilizat", remaining: "Quòta restanta" },
  zh: { title: "平台存储配额", open: "查看存储配额", refresh: "刷新配额", quota: "已分配配额总量", used: "计入配额的用量", remaining: "剩余配额" },
};

export default function AdminStorageCapacityView({ busy, run }: {
  busy: boolean;
  run: (action: () => Promise<void>) => Promise<void>;
}) {
  const { locale } = useLocale();
  const words = copy[locale];
  const [capacity, setCapacity] = useState<AdminStorageCapacity | null>(null);

  function formatBytes(bytes: number) {
    const units = [[1_000_000_000_000, "terabyte"], [1_000_000_000, "gigabyte"],
      [1_000_000, "megabyte"], [1_000, "kilobyte"], [1, "byte"]] as const;
    const [divisor, unit] = units.find(([size]) => bytes >= size) ?? units[4];
    return new Intl.NumberFormat(intlLocale(locale), { style: "unit", unit, maximumFractionDigits: 2 })
      .format(bytes / divisor);
  }

  return <section className="server-admin-accounts" aria-labelledby="admin-storage-capacity-heading">
    <h3 id="admin-storage-capacity-heading">{words.title}</h3>
    <div aria-live="polite" aria-busy={busy}>
      {capacity && <dl className="server-admin-account-facts">
        <div><dt>{words.quota}</dt><dd>{formatBytes(capacity.allocated_quota_bytes)}</dd></div>
        <div><dt>{words.used}</dt><dd>{formatBytes(capacity.used_bytes)}</dd></div>
        <div><dt>{words.remaining}</dt><dd>{formatBytes(capacity.remaining_quota_bytes)}</dd></div>
      </dl>}
    </div>
    <button type="button" disabled={busy} onClick={() => {
      void run(async () => setCapacity(await serverApi.adminStorageCapacity()));
    }}>{capacity ? words.refresh : words.open}</button>
  </section>;
}
