const ROLE_LABELS = {
  mesure: "mesure",
  categorie: "catégorie",
  date: "date",
  texte: "texte",
  identifiant: "identifiant",
  vide: "vide",
};

function formatTop(top) {
  return Object.entries(top || {})
    .map(([k, v]) => `${k} (${v})`)
    .join(", ");
}

export default function ProfileTable({ profile }) {
  const columns = Object.entries(profile.colonnes || {});

  return (
    <>
      <div className="stats">
        <div className="stat">
          <span className="stat-value">{profile.lignes}</span>
          <span className="stat-label">lignes</span>
        </div>
        <div className="stat">
          <span className="stat-value">{profile.doublons}</span>
          <span className="stat-label">doublons</span>
        </div>
        <div className="stat">
          <span className="stat-value">{columns.length}</span>
          <span className="stat-label">colonnes</span>
        </div>
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Colonne</th>
              <th>Rôle</th>
              <th>Manquants</th>
              <th>Uniques</th>
              <th>Détails</th>
            </tr>
          </thead>
          <tbody>
            {columns.map(([name, info]) => (
              <tr key={name}>
                <td className="col-name">{name}</td>
                <td>
                  <span className={`role role-${info.role}`}>
                    {ROLE_LABELS[info.role] || info.role}
                  </span>
                </td>
                <td>
                  {info.manquants}
                  {info.manquants_pct !== undefined ? ` (${info.manquants_pct} %)` : ""}
                </td>
                <td>{info.uniques}</td>
                <td className="details">
                  {info.top
                    ? formatTop(info.top)
                    : info.mean !== undefined
                      ? `min ${info.min} · max ${info.max} · moy. ${info.mean} · méd. ${info.median}`
                      : info.exemples
                        ? `ex. ${info.exemples.join(", ")}`
                        : info.min !== undefined
                          ? `${info.min} → ${info.max}`
                          : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
