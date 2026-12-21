import os
import pickle
from pathlib import Path

import pandas as pd
from flask import Flask, render_template_string, request

app = Flask(__name__)

with open(Path(__file__).with_name("decisiontree.pkl"), "rb") as f:
    model = pickle.load(f)

# Assumed alphabetical (LabelEncoder) codes. Change if your training used others.
CHOICES = {
    "person_gender": ["female", "male"],
    "person_education": ["Associate", "Bachelor", "Doctorate", "High School", "Master"],
    "person_home_ownership": ["MORTGAGE", "OTHER", "OWN", "RENT"],
    "loan_intent": ["DEBTCONSOLIDATION", "EDUCATION", "HOMEIMPROVEMENT", "MEDICAL", "PERSONAL", "VENTURE"],
    "previous_loan_defaults_on_file": ["No", "Yes"],
}
LABELS = {"DEBTCONSOLIDATION": "Debt consolidation", "HOMEIMPROVEMENT": "Home improvement"}

# (name, label, default, min, max, step)
SECTIONS = {
    "About you": [
        ("person_age", "Age", 28, 18, 100, 1),
        ("person_gender", "Gender", "female"),
        ("person_education", "Education", "Bachelor"),
        ("person_income", "Yearly income", 60000, 1, 10000000, 1),
        ("person_emp_exp", "Work experience (years)", 4, 0, 80, 1),
        ("person_home_ownership", "Home ownership", "RENT"),
    ],
    "The loan": [
        ("loan_amnt", "Loan amount", 8000, 500, 100000, 1),
        ("loan_intent", "Purpose", "PERSONAL"),
        ("loan_int_rate", "Interest rate (%)", 11.0, 1, 40, 0.01),
    ],
    "Credit record": [
        ("credit_score", "Credit score", 650, 300, 900, 1),
        ("cb_person_cred_hist_length", "Credit history (years)", 5, 0, 60, 1),
        ("previous_loan_defaults_on_file", "Defaulted on a loan before?", "No"),
    ],
}

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Loan Desk</title>
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400;12..96,600;12..96,800&display=swap" rel="stylesheet">
<style>
:root{--ink:#10312b;--paper:#fbfdfb;--mint:#d9ece2;--line:#a9cbbb;--yes:#0b7a4b;--no:#b3261e}
*{box-sizing:border-box}
body{margin:0;background:var(--mint);color:var(--ink);font-family:'Bricolage Grotesque',system-ui,sans-serif}
main{max-width:1060px;margin:auto;padding:40px 20px;display:grid;grid-template-columns:1fr 320px;gap:24px;align-items:start}
header{grid-column:1/-1}
h1{font-size:clamp(2.6rem,7vw,4.8rem);font-weight:800;letter-spacing:-.04em;margin:0}
header p{margin:6px 0 0;font-size:1.1rem}
form,aside{background:var(--paper);border:2px solid var(--ink);padding:26px}
form{border-radius:4px}
fieldset{border:0;border-bottom:2px dashed var(--line);margin:0 0 22px;padding:0 0 22px;display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:16px}
legend{font-size:1.35rem;font-weight:600;margin-bottom:14px}
label{display:flex;flex-direction:column;gap:5px;font-size:.9rem}
input,select{font:inherit;font-size:1.05rem;color:inherit;background:#fff;border:1.5px solid var(--line);border-radius:4px;padding:10px;width:100%}
:focus-visible{outline:3px solid #e6a817;outline-offset:2px}
button{font:inherit;font-weight:600;font-size:1.15rem;width:100%;padding:15px;background:var(--ink);color:#fff;border:0;border-radius:4px;cursor:pointer}
aside{position:sticky;top:20px;text-align:center;border-radius:4px 4px 40px 4px;box-shadow:8px 8px 0 var(--ink)}
.stamp{margin:34px auto;padding:18px 8px;border:6px double;font-size:2.3rem;font-weight:800;transform:rotate(-8deg);border-radius:10px}
.yes{color:var(--yes)}.no{color:var(--no)}.wait{color:var(--line)}
.stamp{animation:hit .35s ease-out}
@keyframes hit{from{transform:scale(1.7) rotate(-8deg);opacity:0}}
@media(prefers-reduced-motion:reduce){.stamp{animation:none}}
@media(max-width:780px){main{grid-template-columns:1fr}aside{position:static}}
</style></head><body><main>
<header><h1>Loan Desk</h1><p>Fill in the application and get the model’s decision.</p></header>
<form method="post" action="/#result">
{% for title, fields in sections.items() %}
<fieldset><legend>{{ title }}</legend>
{% for f in fields %}
<label>{{ f[1] }}
{% if f[0] in choices %}
<select name="{{ f[0] }}">{% for c in choices[f[0]] %}
<option value="{{ c }}" {% if values[f[0]] == c %}selected{% endif %}>{{ labels.get(c, c|capitalize if c.isupper() else c) }}</option>{% endfor %}
</select>
{% else %}
<input type="number" name="{{ f[0] }}" value="{{ values[f[0]] }}" min="{{ f[3] }}" max="{{ f[4] }}" step="{{ f[5] }}" required>
{% endif %}
</label>
{% endfor %}
</fieldset>
{% endfor %}
<button>Check my application</button>
</form>
<aside id="result" aria-live="polite">
<strong>Decision</strong>
{% if error %}<p class="no">{{ error }}</p>
{% elif result is none %}<div class="stamp wait">Pending</div><p>Your result will be stamped here.</p>
{% else %}
<div class="stamp {{ 'yes' if result else 'no' }}">{{ 'Approved' if result else 'Declined' }}</div>
<p>This loan is {{ share }}% of your yearly income.</p>
{% endif %}
<p><small>A model estimate, not a lender’s offer.</small></p>
</aside>
</main></body></html>"""


@app.route("/", methods=["GET", "POST"])
def home():
    fields = [f for group in SECTIONS.values() for f in group]
    values = {f[0]: f[2] for f in fields}
    result = share = error = None

    if request.method == "POST":
        values.update({k: v for k, v in request.form.items() if k in values})
        try:
            row = {}
            for f in fields:
                name = f[0]
                if name in CHOICES:
                    row[name] = CHOICES[name].index(values[name])
                else:
                    number = float(values[name])
                    if not f[3] <= number <= f[4]:
                        raise ValueError
                    row[name] = number
            ratio = row["loan_amnt"] / row["person_income"]
            row["loan_percent_income"] = round(ratio, 2)
            share = round(ratio * 100)
            data = pd.DataFrame([row])[list(model.feature_names_in_)]
            result = int(model.predict(data)[0]) == 1
        except ValueError:
            error = "Check your entries: one is missing or out of range."

    return render_template_string(
        PAGE, sections=SECTIONS, choices=CHOICES, labels=LABELS,
        values=values, result=result, share=share, error=error,
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
