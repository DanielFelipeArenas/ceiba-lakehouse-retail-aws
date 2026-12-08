"use client";
import styles from "./page.module.css";
export default function Pagination({ page, count, size, onChange }) {
  const pages = Math.max(1, Math.ceil(count / size));
  if (count <= size) return null;
  return <nav className={styles.pagination} aria-label="Paginación de resultados">
    <span>{page * size + 1}–{Math.min((page + 1) * size, count)} de {count}</span>
    <div><button type="button" disabled={page === 0} onClick={() => onChange(page - 1)}>Anterior</button><span>{page + 1} / {pages}</span><button type="button" disabled={page + 1 >= pages} onClick={() => onChange(page + 1)}>Siguiente</button></div>
  </nav>;
}
