import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import RouteQuoteWidget from "./RouteQuoteWidget";

// Home-page From/To price checker; "Book" hands the route to the Taxi page booking form.
export default function HomePriceChecker() {
  const [services, setServices] = useState([]);
  const nav = useNavigate();
  useEffect(() => {
    api.get("/taxi-services").then((r) => setServices(r.data || [])).catch(() => {});
  }, []);
  const onBook = ({ service, pickup, dropoff, stops }) => {
    const q = new URLSearchParams({ book: service.id, pickup: pickup || "", dropoff: dropoff || "" });
    (stops || []).forEach((s) => q.append("stop", s));
    nav(`/taxi?${q.toString()}`, { state: { service } });
  };
  return (
    <div data-testid="home-price-checker">
      <RouteQuoteWidget services={services} onBook={onBook} />
    </div>
  );
}
