import type { MetamorphicTest } from "../../api/types";
import { formatPercent } from "../../utils/format";
import { StatusBadge } from "../StatusBadge";

function cardState(result: string) {
  if (result === "PASS") return "is-pass";
  if (result === "FAIL") return "is-fail";
  return "is-unavailable";
}

export function MetamorphicCards({ tests, threshold }: { tests: MetamorphicTest[]; threshold: number }) {
  return (
    <section className="physics-section" aria-label="Metamorphic physics tests">
      <div className="physics-heading">
        <div>
          <h2>Metamorphic Physics Tests</h2>
          <p>MR1–MR8 physical consistency checks for the active model (pass threshold {formatPercent(threshold, 0)}).</p>
        </div>
      </div>
      <div className="physics-grid">
        {tests.map((test) => (
          <article key={test.test_id} className={`physics-card ${cardState(test.test_result)}`}>
            <div className="physics-card-top">
              <div>
                <strong>{test.test_id} · {test.test_name}</strong>
                <small>Physics validation</small>
              </div>
              <StatusBadge status={test.test_result} />
            </div>
            <p>{test.physics_description}</p>
            <div className="physics-score">
              <span>Success rate</span>
              <strong>{test.success_pct === undefined ? "—" : formatPercent(test.success_pct, 1)}</strong>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
