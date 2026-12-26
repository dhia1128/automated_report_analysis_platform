import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { buildHistogram, formatNum, toNumber } from "../charts";

const COLORS = ["#2f6fed", "#1e7a43", "#a05a00", "#6b3fc4", "#b03070", "#0e7490", "#c0392b"];

const tooltipStyle = {
  borderRadius: 8,
  border: "1px solid #e2e5ea",
  fontSize: "0.85rem",
};

function ChartCard({ title, subtitle, data, dataKey = "count", colorByindex = false }) {
  if (!data || data.length === 0) return null;
  return (
    <div className="chart-card">
      <div className="chart-title">{title}</div>
      {subtitle && <div className="chart-subtitle">{subtitle}</div>}
      <div className="chart-body">
        <ResponsiveContainer width="100%" height={240}>
          <BarChart data={data} margin={{ top: 8, right: 12, bottom: 8, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e8ebf0" vertical={false} />
            <XAxis
              dataKey="label"
              tick={{ fontSize: 11, fill: "#5c6778" }}
              interval={0}
              angle={data.length > 6 ? -25 : 0}
              textAnchor={data.length > 6 ? "end" : "middle"}
              height={data.length > 6 ? 55 : 30}
            />
            <YAxis tick={{ fontSize: 11, fill: "#5c6778" }} allowDecimals={false} width={45} />
            <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(47, 111, 237, 0.08)" }} />
            <Bar dataKey={dataKey} radius={[4, 4, 0, 0]}>
              {data.map((_, i) => (
                <Cell key={i} fill={colorByindex ? COLORS[i % COLORS.length] : "#2f6fed"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export default function Charts({ profile, rows }) {
  const columns = Object.entries(profile.colonnes || {});
  const hasRows = Array.isArray(rows) && rows.length > 0;

  const categorieCharts = columns
    .filter(([, info]) => info.role === "categorie" && info.top)
    .map(([name, info]) => ({
      name,
      data: Object.entries(info.top).map(([label, count]) => ({
        label,
        count,
      })),
      subtitle: "Valeurs les plus fréquentes",
    }));

  const measureCharts = columns
    .filter(([, info]) => info.role === "mesure")
    .map(([name, info]) => {
      if (hasRows) {
        const values = rows.map((row) => toNumber(row[name]));
        return {
          name,
          data: buildHistogram(values),
          subtitle: "Distribution (histogramme)",
          colorByindex: false,
        };
      }
      return {
        name,
        data: [
          { label: "Min", count: info.min },
          { label: "Moyenne", count: info.mean },
          { label: "Médiane", count: info.median },
          { label: "Max", count: info.max },
        ],
        subtitle: "Statistiques (relire le CSV pour l'histogramme)",
        colorByindex: true,
      };
    });

  if (categorieCharts.length === 0 && measureCharts.length === 0) {
    return <p className="muted">Aucune colonne exploitable pour un graphique.</p>;
  }

  return (
    <>
      {categorieCharts.length > 0 && (
        <>
          <h3 className="charts-section-title">Colonnes catégorielles</h3>
          <div className="charts-grid">
            {categorieCharts.map((c) => (
              <ChartCard key={c.name} title={c.name} subtitle={c.subtitle} data={c.data} colorByindex />
            ))}
          </div>
        </>
      )}

      {measureCharts.length > 0 && (
        <>
          <h3 className="charts-section-title">Colonnes mesures</h3>
          <div className="charts-grid">
            {measureCharts.map((c) => (
              <ChartCard
                key={c.name}
                title={c.name}
                subtitle={c.subtitle}
                data={c.data}
                colorByindex={c.colorByindex}
              />
            ))}
          </div>
        </>
      )}
    </>
  );
}

export { formatNum };
