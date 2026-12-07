"use client";
import styles from "./page.module.css";

export default function DashboardRequest({ title, request, valid = true, children }) {
  if (!request.loading && !request.error && valid && request.data != null) return children;
  return (
    <section className={styles.panel} aria-busy={request.loading}>
      <h2>{title}</h2>
      {request.loading ? <>
        <div className={styles.skeletonLine} aria-hidden="true" />
        <p role="status" className={styles.panelNote}>Cargando indicadores…</p>
      </> : <div role="status" className={styles.panelNote}>
        <p>{request.error || "La API devolvió un formato no reconocido."}</p>
        <button type="button" className={styles.departmentLink} onClick={request.retry}>Reintentar</button>
      </div>}
    </section>
  );
}
