# **SG\_Master\_Spec — المواصفات المعمارية والفيزيائية الشاملة لمشروع Solar-Grid AI (v1.1)**

**تاريخ الاعتماد:** أكتوبر 2026 \| **الإصدار المعماري:** v1.1 (Locked Baseline)  
**المرجع التوأم لبيانات المشروع:** [SG\_Data\_Spec](https://docs.google.com/document/d/1vP8Tfvc5jOuItx3N6i2FBjcy0FfoLTzppO-G02dkLZM/edit) \| **وثيقة التتبع الحي:** [SolarGrid\_Live\_State](https://docs.google.com/document/d/17lpZaNbLc4VmUvDCzns4N7zwj20Dhg8zBu9LPP3iBMc/edit)

**المراجع المعمارية والهندسية:** [Solar-Grid\_AI\_Master\_Brain](https://docs.google.com/document/d/1yvAnyE8CGekXr6kHR8R5rCJRCKVs4CLocowZqFVH3ek/edit) \| [الوثيقة المرجعية الهندسية الشاملة](https://docs.google.com/document/d/1Y8kEXUJVHJN1_xO9cpA6fJMA1MQntPyIu91cd9b8aC4/edit) \| [دليل المذاكرة الكامل للمعمارية v1.1](https://drive.google.com/file/d/1bcmNKcCNXyElzmL49Yqv8ya9azGDD_SG/view) \| [الكتيب المصور للمعمارية](https://drive.google.com/file/d/1ijB2vyQEX2CTK4pIxxLpwk-5WzT4ASve/view)  
\|---\|---\|

# **1\. الرؤية الهندسية، الهوية العلمية، وفلسفة التصميم (Engineering Vision & Core Philosophy)**

## **الهوية والتصنيف العلمي**

مشروع **Solar-Grid AI** هو منصة برمجية وهندسية تدمج النمذجة الفيزيائية الدقيقة مع خوارزميات التعلم الآلي لتقديم ثلاثة حلول متكاملة لمحطات الطاقة الكهروضوئية:

1. **التنبؤ اليومي المسبق بالقدرة المولدة (Day-Ahead PV Generation Forecasting):** إنتاج تنبؤ ساعي بدقة عالية لليوم التالي (D+1) لدعم مشغلي الشبكات الكهربائية ومحطات التوليد.  
2. **كشف تراكم الأتربة والأعطال (Soiling & Fault Detection):** تتبع مؤشر الأداء المصحح حرارياً وكشف خسائر الاتساخ بدقة وتحديد توقيت التنظيف الأمثل، مع عزل الأعطال الكهربائية المفاجئة.  
3. **ضمان الجودة عبر اختبارات التحول الفيزيائي (Metamorphic Testing):** فحص النماذج واختبار سلوكها الرياضي للتأكد من انصياعها لقوانين الديناميكا الحرارية والبصريات الشمسية قبل اعتمادها للإنتاج.

**التصنيف الدقيق:** يتبع المشروع نهج **Physics-Guided Machine Learning (PGML)**. ولا يُصنف كنظام شبكات عصبية موجهة فيزيائياً بالمعنى الضيق (PINNs)؛ فالنظام لا يعتمد على دمج معادلات تفاضلية جزئية صلبة داخل دالة الخسارة أثناء تحسين الأوزان، بل يوظف المعرفة الفيزيائية في أربعة محاور حاسمة:

* بناء ميزات إشعاعية وحرارية دقيقة عبر هندسة الميزات (`packages/solar_core/features.py`).  
* صياغة المتغير الهدف كنسبة من السقف الفيزيائي للسماء الصافية المعايرة (`r = actual / clear_sky`).  
* فرض قيود الرتابة الفيزيائية (`monotone_constraints`) على معاملات الموديل أثناء التدريب.  
* مراقبة مخرجات النماذج في بيئة التشغيل من خلال حارس فيزيائي برمجي مستقل (`packages/solar_core/validator.py`).

## **المشكلة الهندسية والصناعية**

تواجه الشبكات الكهربائية الحديثة تحدياً تشغيلياً حرجاً؛ فالشبكة لا تملك سعات تخزينية ضخمة للطاقة. حدوث خطأ بالتنبؤ بالزيادة يهدد استقرار التردد ويتطلب تفريغاً قسرياً، بينما حدوث خطأ بالنقصان يضطر مشغلي الشبكة إلى تشغيل محطات توليد غازية سريعة واحتياطية باهظة التكلفة.

تقع نماذج التعلم الآلي الصندوق الأسود (Black-box ML) التقليدية في أخطاء فيزيائية فادحة عند التنبؤ المباشر بالكيلوواط من بيانات الطقس، ومنها:

* إنتاج طاقة افتراضية خلال ساعات الليل.  
* توقع طاقة تتجاوز سعة العواكس الكهربائية أو السعة الاسمية للألواح.  
* ربط ارتفاع درجات الحرارة بارتفاع الإنتاج (ارتباط إحصائي زائف ناتج عن تزامن درجات الحرارة المرتفعة مع صفاء السماء صيفاً)، متجاهلة الانحدار الحراري لكفاءة أشباه الموصلات.  
* العجز عن التمييز بين الانخفاض التدريجي في الإنتاج الناتج عن الأتربة والانخفاض المفاجئ الناتج عن الأعطال الكهربائية دون وجود حساسات إشعاع إضافية باهظة الثمن.

## **المبادئ المعمارية السبعة الحاكمة**

استناداً إلى [دليل المذاكرة الكامل للمعمارية v1.1](https://drive.google.com/file/d/1bcmNKcCNXyElzmL49Yqv8ya9azGDD_SG/view)، يخضع النظام لسبعة مبادئ معمارية صارمة:

1. **Decoupled Monolith:** مستودع كود أحادي منظم ومقسم إلى ثماني غرف معزولة منطقياً بحدود وعقود برمجية واضحة، ويعمل ببيئة حاويات موحدة عبر `Docker Compose`.  
2. **Batch-Driven Architecture:** يُنفذ التنبؤ بجدولة يومية مسبقة (`worker`) وتُخزن النتائج في قاعدة بيانات `PostgreSQL`، بينما تقتصر واجهة `FastAPI` على استرجاع البيانات للقراءة فقط (Read-Only JSON) لتقليل زمن الاستجابة إلى أجزاء من الميلي ثانية.  
3. **محرك فيزيائي مشترك واحد (`solar_core`):** مكتبة كود مشتركة تضم دوالاً نقية (Pure Functions) مستقلة عن قواعد البيانات أو الشبكة أو التوقيت المحلي للنظام، تُستخدم في خطوط المعالجة والتدريب والتشغيل واختبارات الجودة لمنع تباين الحسابات (Training-Serving Skew).  
4. **Contract-First & Mock-First Design:** تثبيت وثائق الربط (`docs/openapi.json` ومصفوفة الميزات وهيكل قاعدة البيانات) قبل الشروع في البرمجة، مع توفير وضع المحاكاة `MOCK=1` لتمكين تطوير واجهة المستخدم بالتوازي.  
5. **الرقابة الفيزيائية الشفافة (Physics Guardrail \+ Dual Logging):** حساب سقف الإنتاج النظري واعتماد نسبة الموديل مع فحص المخرجات بحارس فيزيائي يسجل الرقمين الخام والمعدل برمجياً لمتابعة انحراف النموذج (Model Drift).  
6. **الأرقام قبل الرأي (Evidence-Based Evaluation):** إخضاع النماذج لدراسة استئصال (Ablation Study) من `M0` إلى `M4` مع اشتراط اجتياز بوابة الفحص الميتا-مورفي (Metamorphic Gate) قبل الترقية التشغيلية.  
7. **الشفافية المطلقة بين الحقيقي والمحاكى (`REAL` vs. `SIMULATED`):** الاعتماد على قياسات حقيقية للمحطة والطقس، مع حصر المحاكاة الرياضية في عمليات بث السيناريوهات وتوليد حالات الاتساخ والأعطال ذات الإجابات المرجعية الدقيقة لتقييم الخوارزميات.

## **الهيكل التنظيمي والمسارات الهندسية**

وفقاً لميثاق الحوكمة في [Solar-Grid\_AI\_Master\_Brain](https://docs.google.com/document/d/1yvAnyE8CGekXr6kHR8R5rCJRCKVs4CLocowZqFVH3ek/edit)، يتوزع فريق العمل المكون من 10 مهندسين على 5 مسارات تخصصية بإشراف معماري وإداري:

* **Tech Lead (المعماري التقني):** أحمد سعد حسن هلال — مسؤول عن القرارات التصميمية، وتطوير الحزمة الفيزيائية `solar_core/physics.py`، وإعداد ملف المحطة `plant_config.yaml`، وبناء النموذج الأساسي، ومراجعة كود التعديلات (Pull Requests).  
* **Team Leader (الإدارة والتنسيق):** مريم سليم (Mariam Selim) — مسؤولة عن إدارة المهام، وتتبع الجدول الزمني، والتنسيق التشغيلي بين المسارات.  
* **المسارات الخمسة (مهندسان لكل مسار):**  
  * **مسار البيانات (Data Track):** إدارة الغرفة 1 (`data_pipeline/`) وتطوير وحدتي `config.py` و `validator.py` في المحرك الفيزيائي المشترك.  
  * **مسار التعلم الآلي (ML Track):** إدارة الغرفة 3 (`ml_training/`) وتطوير خوارزميات `features.py` و `soiling.py` و `sim.py`، بالتعاون مع المعماري التقني في `physics.py`.  
  * **مسار الواجهة الخلفية (Backend Track):** إدارة الغرفة 4 (`PostgreSQL`) والغرفة 5 (`worker/`) والغرفة 6 (`FastAPI`).  
  * **مسار واجهة المستخدم (Frontend Track):** تطوير الغرفة 7 (`ui/`) باستخدام React و Vite و Recharts لبناء الشاشات الثلاث.  
  * **مسار ضمان الجودة (QA Track):** قيادة الغرفة 8 (`tests/`)، وتنفيذ اختبارات التحول `MR1–MR8`، وبناء تكامل النظم والتحقق الآلي في GitHub Actions CI.

# **2\. البطاقة الهندسية الرسمية للمحطة (`plant_config.yaml` Baseline)**

تم تثبيت الإعدادات المرجعية للمحطة وفقاً لبيانات [الوثيقة المرجعية الهندسية الشاملة](https://docs.google.com/document/d/1Y8kEXUJVHJN1_xO9cpA6fJMA1MQntPyIu91cd9b8aC4/edit) بالمواصفات الهندسية التالية:

| المعامل الهندسي | القيمة المعتمدة | الوصف والتأصيل الفيزيائي |
| ----- | ----- | ----: |
| `plant_id` | `dka_01` | معرف المحطة: Desert Knowledge Australia Solar Centre (Site 14, Kyocera, Alice Springs). |
| `lat` | `-23.7618` | خط العرض الجغرافي بالدرجات العشرية (جنوباً). |
| `lon` | `133.8748` | خط الطول الجغرافي بالدرجات العشرية (شرقاً). |
| `tz` | `Australia/Darwin` | المنطقة الزمنية الرسمية (توقيت أستراليا المركزي ACST \= UTC+09:30 ثابت بدون توقيت صيفي). |
| `panel_technology` | `poly-Si` | تقنية الخلايا: ألواح سيليكون متعدد التبلور (Polycrystalline Silicon) بتثبيت أرضي ذي زاوية ثابتة. |
| `capacity_kwp` | `5.4` | السعة القصوى الاسمية للألواح (kWp) عند ظروف الاختبار القياسية (STC: 1000 W/m², 25°C). |
| `inverter_max_kw` | `5.0` | سقف قدرة العاكس الكهربائي بالتيار المتردد (AC). يحدث عنده ظاهرة قص القمة (Inverter Clipping). |
| `tilt` | `20.0` | زاوية ميل الألواح عن الأفق بالدرجات. |
| `azimuth` | `0.0` | زاوية اتجاه الألواح بالدرجات (موجّهة للشمال الجغرافي الحقيقي لأن الموقع في النصف الجنوبي للأرض). |
| `gamma` | `-0.004` | معامل الفقد الحراري للقدرة (لكل درجة مئوية فوق 25°C بمعدل انخفاض 0.4%/°C). |
| `calibration_factor` | `0.92` | معامل المعايرة الموقعي الثابت (محسوب إحصائياً بقيمة 0.924 من وسيط أصفى ساعات التدريب ذات الإشعاع المائل \>= 500 W/m²). |
| `night_zenith_deg` | `90.0` | زاوية سمت الرأس الظاهرية الحدية (`apparent_zenith >= 90.0°`) لاعتبار الوقت ليلاً إلى جانب عتبة `clear_sky_kw < 0.1 kW`. |
| `min_clear_sky_kw` | `0.1` | الحد الأدنى لقدرة السماء الصافية لمنع أخطاء القسمة الصفرية وقت الشروق والغروب (\~2% من السعة). |
| `max_ratio_clip` | `1.25` | السقف الرياضي لنسبة الإنتاج لاستيعاب ظاهرة تعزيز السحب الإشعاعي (Cloud Enhancement). |
| `poa_min_wm2` | `500.0` | العتبة الدنيا للإشعاع المائل المعتمد في تتبع اتساخ الألواح لضمان استقرار التشغيل الكهربائي. |
| `min_valid_hours_per_day` | `4` | الحد الأدنى من الساعات الصالحة لاعتماد الحساب اليومي لمؤشر الأداء المصحح حرارياً. |
| `clipping_guard_kw` | `4.95` | تحقق محطة Site 14 من الصيغة النسبية `0.99 × inverter_ac_cap_kw` (`DEFAULT_CLIP_MARGIN = 0.01`) لاستبعاد ساعات تشبع العاكس من حسابات الاتساخ وضمان دقة قياس الفقد الفعلي. |
| `rolling_window_days` | `7` | نافذة التنعيم الإحصائي لوسيط مؤشر الأداء لطرد ضوضاء القراءات العابرة والغيوم الجزئية. |
| `ref_clean_days` | `14` | عدد الأيام المرجعية النظيفة المطلوبة لتأسيس خط الأساس لمؤشر الأداء. |
| `max_ref_drift_below_cal` | `0.015` | القيد الصارم لمنع انجراف المرجع النظيف بأكثر من 1.5% دون قيمة المعايرة المعتمدة. |
| `watch_loss_pct` | `2.0` | نسبة الفقد الإشعاعي بسبب الأتربة لإطلاق حالة المراقبة (Watch Status). |
| `clean_loss_pct` | `4.0` | نسبة الفقد التي توجب إصدار توصية تنظيف الألواح صيانةً للكفاءة واقتصاديات التشغيل. |
| `recovery_jump_pts` | `2.0` | قفزة التحسن في مؤشر الأداء (+2.0 نقطة مئوية خلال 3 أيام) لتأكيد غسيل الألواح أو هطول الأمطار. |
| `fault_drop_pct` | `10.0` | نسبة الهبوط اليومي الفوري في الأداء (-10% في يوم واحد) لتسجيل اشتباه عطل فني بدلاً من الاتساخ. |
| `model_warn_intervention` | `0.05` | نسبة تدخل الحارس الفيزيائي في تعديل التوقعات النهارية لإطلاق تحذير انحراف أسبوعي (5%). |
| `model_crit_intervention` | `0.15` | نسبة التدخل الأسبوعي لإطلاق تنبيه حرج بانحراف النموذج يستدعي إعادة التدريب (15%). |

# **3\. المعمارية التفصيلية: الغرف الثمان ودورة اليوم الكامل (The 8 Architectural Rooms)**

```
[ المصادر الخارجية ] ──> E1: DKA Solar Centre (بيانات المحطة) + E2: Open-Meteo (بيانات الطقس والرياح)
                               │
               ┌───────────────┴────────────────┐
               ▼                                ▼
┌──────────────────────────────┐ ┌──────────────────────────────┐
│ الغرفة 1: خط معالجة البيانات │ │ الغرفة 2: المحرك المشترك      │
│ (data_pipeline/ - أوفلاين)    │ │ (packages/solar_core/ - نقي) │
└──────────────┬───────────────┘ └──────────────┬───────────────┘
               │                                │
               ▼                                ▼
┌──────────────────────────────┐ ┌──────────────────────────────┐
│ الغرفة 4: قاعدة البيانات      │ │ الغرفة 3: تدريب النماذج       │
│ (PostgreSQL 16 - تخزين وتتبع) │ │ (ml_training/ - أوفلاين M0-M4)│
└──────────────▲───────────────┘ └──────────────┬───────────────┘
               │                                │ (ترقية النماذج)
               ├────────────────────────────────▼
               │                 ┌──────────────────────────────┐
               │                 │ الغرفة 8: بوابات الجودة      │
               │                 │ (tests/ MR1-MR8 & CI Gate)   │
               │                 └──────────────┬───────────────┘
               │                                │
               ├────────────────────────────────┘
               ▼
┌──────────────────────────────┐
│ الغرفة 5: المهام الخلفية     │ ──> worker/ (replay_job, soiling_job, forecast_job)
└──────────────┬───────────────┘
               ▼
┌──────────────────────────────┐
│ الغرفة 6: واجهة البرمجة      │ ──> api/ (FastAPI - 8 Endpoints - Read Only JSON)
└──────────────┬───────────────┘
               ▼
┌──────────────────────────────┐
│ الغرفة 7: واجهة العرض للمستخدم│ ──> ui/ (React + Vite + Recharts - 3 Dashboards)
└──────────────────────────────┘
```

## **البنية التحتية وحوكمة التطوير**

* **الحاويات:** تشغيل النظام بالكامل عبر `Docker Compose` لتوحيد بيئة التطوير والتشغيل.  
* **الأتمتة البرمجية (`Makefile`):** توفير أوامر معيارية موحدة:  
  * `make up`: تشغيل قاعدة البيانات والسيرفر والواجهة والمهام المجدولة.  
  * `make test`: تشغيل جميع الاختبارات الأحادية والتكاملية والميتا-مورفية.  
  * `make demo`: ملء قاعدة البيانات بالبيانات التاريخية وتشغيل المحاكاة الفورية.  
  * `make train`: تشغيل دورة تدريب النماذج وتقييمها وحفظ المخرجات.  
  * `make e2e`: فحص تكامل النظام البرمجي الشامل من الواجهة حتى قاعدة البيانات.  
* **التكامل المستمر (GitHub Actions CI):** فرض اجتياز جميع اختبارات الوحدات، وعقود الواجهة البرمجية، واختبارات التحول الفيزيائي بنسبة لا تقل عن 95% لكل علاقة قبل دمج أي كود في الفرع الرئيسي.

## **دورة التنفيذ اليومية المنسقة (`advance_day(D)`)**

تتم إدارة اليوم التشغيلي عبر أربع مراحل متتالية:

1. **مهمة إعادة البث (`replay_job`):** استخراج قياسات اليوم `D` وحقنها ساعة بساعة في جدول `measurements` باستخدام مسار الإدخال أو استدعاء مستودع البيانات المشترك بآلية التحديث عند التعارض (`UPSERT`).  
2. **مهمة تقييم الاتساخ وصحة المحطة (`soiling_job` \- الساعة 00:30 UTC):** قراءة قياسات اليوم `D` حتى نقطة الإسناد `as_of`، وحساب مؤشر الأداء الحراري وتصنيف الحالة وكشف الأعطال عبر `solar_core.soiling`، وكتابة النتائج في جدولي `plant_health_daily` و `alerts`.  
3. **مهمة التنبؤ بالإنتاج (`forecast_job` \- الساعة 06:00 UTC):** سحب توقعات الطقس لليوم التالي `D+1`، واستدعاء مصفوفة الميزات عبر `solar_core.features`، وتطبيق الموديل المعتمد لحساب النسبة المتوقعة، ودمج معامل فقد الأتربة، وتمرير الأرقام على المفتش الفيزيائي `solar_core.validator`، وحفظ التوقعات الخام والنهائية وسقف السماء الصافية في جدول `predictions`. (في حال انقطاع الطقس أو تعذر تحميل النموذج، يتم التحول الآلي للنموذج البديل مع وسم `fallback_used = True`).  
4. **تحديث واجهة المستخدم (`UI Polling`):** إجراء استطلاع دوري من واجهة المتصفح كل 30 ثانية لتحديث الرسوم البيانية والجداول بالاعتماد على أحدث طابع زمني متوفر في قاعدة البيانات (`MAX(ts_utc)`).

## **تفصيل الغرف الثمان**

* **الغرفة 1 — خط أنابيب البيانات (`data_pipeline/` \- Offline):**  
  تنفيذ معالجة البيانات عبر سبع مراحل محكمة: فحص البصمة الرقمية للملفات الأولية (SHA-256 Manifest)، ومواءمة المناطق الزمنية بطرح 9.5 ساعة من توقيت المحطة للتحويل إلى UTC، ثم تجميع البيانات ساعياً بالأمر `resample('1h', closed='right', label='right')` مع دمج رياح Open-Meteo وحساب حرارة اللوح الفيزيائية، وتطبيق معايير الجودة لتصنيف القراءات بخمسة أوسمة (`ok`, `interpolated`, `missing`, `fault_suspect`, `out_of_range`) مع حظر الملء بالصفر `fillna(0)` وتطبيق **سياسات الأوسمة الثلاث (`Quality Flag Policies`)**: التدريب `TRAINABLE_FLAGS = ('ok', 'interpolated')`، وتتبع الاتساخ وفق المعيار IEC 61724-1 `SOILING_FLAGS = ('ok',)` (استبعاد `interpolated` و `missing` و `out_of_range` و `fault_suspect`)، وأدلة الأعطال `FAULT_EVIDENCE_FLAGS = ('fault_suspect',)` (عزلها عن التدريب واتجاهات الاتساخ مع حفظها لأدلة الأعطال)، ثم استخراج معامل المعايرة `0.92` من بيانات التدريب فقط، وتقسيم البيانات زمنياً (70% تدريب، 15% تحقق، 15% اختبار مقفول)، ثم تخزين المخرجات في قاعدة البيانات أو ملفات المرحلة النظيفة. (راجع تفاصيل قاموس البيانات في [SG\_Data\_Spec](https://docs.google.com/document/d/1vP8Tfvc5jOuItx3N6i2FBjcy0FfoLTzppO-G02dkLZM/edit)).  
* **الغرفة 2 — المحرك الفيزيائي المشترك (`packages/solar_core/` \- Shared Engine):**  
  مكتبة برمجية نقية تُثبت عبر `pip install -e packages/solar_core`، وتتضمن:  
  * `__init__.py`: تعريف ثابت الإصدار المعماري `CORE_VERSION` لتوثيقه مع كل تنبؤ.  
  * `config.py`: تحميل والتحقق من صحة ملف الإعدادات `plant_config.yaml`.  
  * `physics.py`: حساب مسار الشمس، والإشعاع المائل، ونموذج Faiman الحراري، وسقف قدرة السماء الصافية.  
  * `features.py`: بناء مصفوفة الميزات الرياضية `FEATURE_COLUMNS` وتوليد النسبة الهدف `r`.  
  * `validator.py`: تطبيق القواعد الفيزيائية الصلبة والناعمة لحماية التوقعات.  
  * `soiling.py`: حساب مؤشر الأداء المصحح حرارياً وكشف الاتساخ والانجراف المرجعي والأعطال.  
  * `sim.py`: توليد محاكاة الاتساخ التدريجي وهطول الأمطار والأعطال الكهربائية لاختبار النظم.  
* **الغرفة 3 — تدريب النماذج والأبحاث الأوفلاين (`ml_training/` \- Offline):**  
  بناء ومقارنة النماذج من `M0` إلى `M4`، وتدريب الموديل الرئيسي `M3` بأوزان تعتمد على قدرة السماء الصافية مع تفعيل قيود الرتابة، وحصر التقييم على بيانات التحقق فقط (Validation)، وتصدير النماذج حصرياً بهيئة `model.json` و `metadata.json` مع الحظر التام لملفات `pickle` لضمان الأمان البرمجي، وترقية النموذج عبر `python -m ml.promote` بعد استيفاء شروط بوابات الجودة.  
* **الغرفة 4 — قاعدة البيانات التشغيلية (`db/init/*.sql` \- PostgreSQL 16):**  
  هيكل بيانات علائقي يتكون من ستة جداول رئيسية تدعم عمليات الدمج والتحديث الذاتي (`UPSERT`)، وتعتمد `plant_id` كمفتاح عزل أساسي.  
* **الغرفة 5 — المهام الخلفية المجدولة (`worker/` \- APScheduler 3.11.3):**  
  طبقة تنفيذية لعزل المهام المجدولة عن الحسابات الفيزيائية، وتعمل وفق ست خطوات معيارية (بدء السجل، جلب الإعدادات والبيانات، استدعاء المحرك الفيزيائي، فحص النتائج، حفظ المخرجات، تسجيل اكتمال المهمة)، مع الاعتماد على معاملات الإسناد الزمني الصريحة `--as-of` وحظر استدعاء التوقيت الحالي للنظام داخل منطق العمليات.  
* **الغرفة 6 — واجهة التطبيقات الخلفية (`api/` \- FastAPI \+ Pydantic):**  
  معمارية ثلاثية الطبقات (المسارات `routers`، والخدمات `services`، ومستودعات البيانات `repositories`)، توفر ثمانية مسارات برمجية (سبعة للقراءة ومسار واحد مخصص لمحاكاة القياسات)، مع حماية تطابق مواصفة `openapi.json` في CI، واستخدام `MAX(ts_utc)` كمرجع تلقائي للاستعلامات عند غياب التاريخ الموجه.  
* **الغرفة 7 — واجهة المستخدم التفاعلية (`ui/` \- React \+ Vite \+ Recharts):**  
  ثلاث لوحات متابعة (لوحة التنبؤ والتشغيل `Dashboard`، ولوحة صحة المحطة والاتساخ `Plant Health`، ولوحة استقرار النموذج والرقابة الفيزيائية `Model Health`) تتصل عبر ملف خدمات مركزي واحد `api.js`، وتعتمد التحديث التلقائي، وتحول التوقيت إلى النطاق المحلي للمحطة، وتلتزم بمعالجة حالات الواجهة الأساسية (التحميل، والخطأ، وخلو البيانات) دون إجراء حسابات علمية داخل المتصفح.  
* **الغرفة 8 — ضمان الجودة وبوابات الاختبار (`tests/` \+ GitHub Actions CI):**  
  هرم اختبارات متكامل يشمل اختبارات سلامة البيانات، والاختبارات الأحادية، واختبارات التطابق الذهبي (Golden Tests)، واختبارات التحول الفيزيائي الثمانية (`MR1–MR8`)، واختبارات العقود البرمجية، واختبارات التدفق الشامل (`make e2e`).

# **4\. التأصيل الفيزيائي والمعادلات الرياضية والنماذج (Physical Equations & ML Models)**

تستند جميع الحسابات الهندسية إلى المراجع العالمية المعتمدة: **NREL PVWatts v5 (Dobos 2014\)**، و**Sandia pvlib**، و**IEC 61724-1**، و**IEC 61853-2 / Faiman (2008)**.

## **1\. موقع الشمس وإشعاع السماء الصافية (`solar_core/physics.py`)**

* تُحسب زوايا مسار الشمس (زاوية الارتفاع `solar_elevation`، وزاوية السمت `solar_azimuth`، وزاوية اتجاه قمة الرأس `solar_zenith`) اعتماداً على إحداثيات المحطة والتوقيت العالمي المنسق UTC عبر مكتبة `pvlib.solarposition.get_solarposition`.  
* يُحسب إشعاع السماء الصافية على المستوى الأفقي الكلي (`G_clear_GHI`)، والمباشر العمودي (`G_clear_DNI`)، والمشتت الأفقي (`G_clear_DHI`) عبر نموذج Ineichen، ثم يُسقط الإشعاع على سطح الألواح المائل بزاوية 20° باتجاه الشمال للحصول على الإشعاع المائل في السماء الصافية `G_POA_clear` بوحدة W/m² باستخدام نموذج التحويل القياسي (`isotropic` الافتراضي في `pvlib`) في دالة `pvlib.irradiance.get_total_irradiance`.  
* **دلالات الطابع الزمني وإزاحة منتصف الساعة الشمسية (`Timestamp Semantics`):** تُمثل قراءات كل صف عند `ts_utc` متوسط الساعة السابقة `(t - 1h, t]` الموسوم بنهاية الفترة `t` (سواء في بيانات Open-Meteo الساعية أو تجميع DKA بالأمر `resample('1h', closed='right', label='right')`). تظل دوال `solar_core/physics.py` لحظية (Instantaneous) لأي طابع زمني يُمرر لها، بينما تعتمد `features.build_features` و `features.extract_features` افتراضياً إزاحة منتصف الفترة `HOURLY_LABEL_TO_CENTER = pd.Timedelta(minutes=30)` لحساب زوايا الشمس وسقف السماء الصافية و `kc` عند `ts_utc - 30min` (بما يقلل انحياز الشروق والغروب إلى `< 3%`) مع إبقاء فهرس المخرجات والترميز الزمني الدوري (`hour_sin`/`cos`, `doy_sin`/`cos`) مرتبطين بـ `ts_utc`.

## **2\. النموذج الحراري للوح الكهروضوئي (Faiman Module Temperature Model)**

نظراً لعدم توفر قراءة لحرارة الألواح (`temp_module_c`) في بيانات محطة Site 14 (حيث تقيس المحطة حرارة الهواء المحيط `temp_air_c` فقط)، ونظراً لارتفاع حرارة الألواح الداكنة تحت الشمس بنحو 20°C إلى 25°C مقارنة بالجو المحيط، يتم تقدير حرارة الخلايا فيزيائياً عبر معادلة Faiman القياسية (IEC 61853-2):

```
T_module = T_air + G_POA / (U0 + U1 × wind_speed)
```

حيث:

* `T_module`: درجة حرارة اللوح المحسوبة (°C).  
* `T_air`: درجة حرارة الهواء المحيط على ارتفاع مترين (°C).  
* `G_POA`: الإشعاع الشمسي الكلي الساقط على مستوى الألواح المائل (W/m²).  
* `wind_speed`: سرعة الرياح على ارتفاع 10 أمتار (m/s) المستوردة من Open-Meteo لتعويض حساس الرياح المتعطل بالموقع.  
* المعاملات المعتمدة للألواح السيليكونية ذات التثبيت الأرضي المفتوح: `U0 = 25.0 W/(m²·°C)` و `U1 = 6.84 W/(m²·°C) / (m/s)`.

## **3\. سقف إنتاج السماء الصافية المعاير («الجبل الفيزيائي» \- `clear_sky_kw`)**

يُحسب سقف الإنتاج النظري الأقصى للمحطة عند خلو السماء من السحب طبقاً لنموذج NREL PVWatts v5 على مرحلتين:

**أولاً: حساب القدرة النظرية الخام:**

```
P_theory_kw = capacity_kwp × (G_POA_clear / 1000.0) × [ 1.0 + gamma × (T_module_clear - 25.0) ]
```

**ثانياً: تطبيق المعايرة الموقعية وسقف العاكس الكهربائي:**

```
clear_sky_kw = min( inverter_max_kw, calibration_factor × P_theory_kw )
```

مع تصفير القيمة حتماً في ساعات الليل:

```
if is_night:
    clear_sky_kw = 0.0
```

حيث:

* `capacity_kwp = 5.4 kWp`  
* `gamma = -0.004 /°C`  
* `calibration_factor = 0.92` (يعكس الكفاءة الفعلية للمحطة والتوصيلات والتشتت الإشعاعي بعد سنوات التشغيل).  
* `inverter_max_kw = 5.0 kW` (السقف المادي للعاكس).

## **4\. معالجة معضلة الشروق والغروب ودالة الليل (`is_night`)**

لمنع انفجار العمليات الحسابية عند القسمة على قيم إشعاع شديدة الصغر وقت بزوغ الشمس أو مغيبها (والتي تسببت في وصول مؤشر الأداء الخام في سجلات المحطة إلى أرقام غير منطقية تجاوزت 100,000%)، تُعرف حالة الليل فيزيائياً وبرمجياً بالدالة:

```
is_night = (apparent_zenith >= 90.0) or (clear_sky_kw < 0.1)
```

تُستبعد الساعات التي يتحقق فيها هذا الشرط تماماً من حسابات نسب التدريب، مع إلزام النموذج وحارس الجودة بقفل التوقع عند الصفر التام خلالها.

## **5\. التنبؤ الهجين بالنسبة ودمج الفقد الناتج عن الاتساخ**

**أثناء تجهيز بيانات التدريب (`features.make_target`):**  
تقتصر معالجة البيانات النهارية الصالحة (`not is_night`) على استخراج النسبة النظيفة الهدف `r` ومؤشر صفاء السماء `kc`، مع إتاحة تمرير نسبة فقد الأتربة التاريخية السببية `soiling_loss_pct` (في النطاق `[0.0, 100.0)` مع استبعاد أيام البداية الباردة `cold-start` التي لا تملك مرجع اتساخ من التدريب) لتطبيع الإنتاج المقاس وتلافي خصم الأتربة مرتين في `forecast_job`:

```
cleanliness = 1.0 - soiling_loss_pct / 100.0   # 1.0 when soiling_loss_pct is None
r = clip( actual_power_kw / (clear_sky_kw * cleanliness), 0.0, 1.25 )
sample_weight = clear_sky_kw ** 2
kc = clip( ghi_forecast_wm2 / clear_sky_ghi_wm2, 0.0, 1.2 )
```

**أثناء التشغيل الفعلي للتنبؤ (`forecast_job`):**

1. يتنبأ النموذج بالنسبة الصافية المتوقعة: `r_hat = predict_ratio(model, X)`.  
2. تُحسب القدرة الصافية الخام: `clean_raw_kw = r_hat × clear_sky_kw`.  
3. يُدمج أثر الأتربة المتراكمة المسجل في آخر قراءة يومية صالحة بجدول `plant_health_daily`:

```
raw_model_kw = clean_raw_kw × ( 1.0 - soiling_loss_pct / 100.0 )
```

4. تُمرر القيمة `raw_model_kw` إلى الحارس الفيزيائي لإنتاج القيمة النهائية المعتمدة `final_kw`.

## **6\. تدرج النماذج في دراسة الاستئصال (Ablation Study M0–M4)**

* **M0 (Persistence Baseline):** نموذج الثبات المرجعي؛ يفترض أن إنتاج الساعة `h` في اليوم التالي `D+1` يطابق تماماً إنتاج نفس الساعة في اليوم الحالي `D`:

```
P_hat(D+1, h) = P_actual(D, h)
```

يُعد هذا النموذج خط الأساس الرياضي؛ ولا يُقبل أي نموذج ذكاء اصطناعي في المنظومة ما لم يحقق قيمة موجبة لمؤشر المهارة الإحصائية (`Skill Score > 0`).

* **M1 (Plain XGBoost on Raw Weather):** نموذج تعزيز تدرج شجري قياسي يتنبأ بالإنتاج بالكيلوواط مباشرة من بيانات الطقس والزمن الخام دون الاستعانة بميزات `pvlib` ودون فصل سقف السماء الصافية.  
* **M2 (Physics-Feat XGBoost):** نموذج يتنبأ بالكيلوواط مباشرة مع تغذيته بمخرجات المحرك الفيزيائي (`clear_sky_pu`, `solar_elevation`, `solar_azimuth`, `kc`, `temp_module_c`) كمدخلات إضافية.  
* **M3 (Physics-Guided Ratio XGBoost — النموذج الإنتاجي المعتمد):**  
  * يتنبأ بالنسبة `r` بدلاً من الكيلوواط المطلق.  
  * يُدرب باستخدام أوزان العينات المشروطة فيزيائياً:

```
sample_weight = clear_sky_kw ** 2
```

    تأصيل الوزن الفيزيائي: نظراً لأن الخطأ الفعلي في القدرة هو `ΔP² = clear_sky_kw² × (r - r_hat)²`، فإن استخدام هذا الوزن يجعل دالة تقليل مربع الخطأ في النسبة مطابقة تماماً لتقليل مربع الخطأ في الكيلوواط الفعلي، مما يوجه النموذج للتركيز على ساعات الظهيرة ذات الإنتاج العالي وإهمال تشتت الشروق والغروب.

    

  * يفرض قيود الرتابة الفيزيائية (`monotone_constraints`):  
    * `+1` لكل من: الإشعاع الكلي `ghi_wm2`، والإشعاع المباشر `dni_wm2`، ومؤشر الصفاء `kc`.  
    * `-1` لكل من: نسبة تغطية السحب `cloud_cover`، وحرارة الهواء `temp_air_c`، وحرارة اللوح `temp_module_c`.  
    * `0` لباقي المتغيرات الهندسية والزمنية.  
* **M4 (LSTM Time-Series Experiment):** نموذج تجريبي اختياري يعتمد على الشبكات العصبية التكرارية وتحليل النوافذ الزمنية التسلسلية؛ ويبقى مقيداً في بيئة التجارب ولا يرقى للإنتاج إلا إذا تجاوز دقة `M3` بنسبة تفوق 5% على بيانات التحقق واجتاز كافة بوابات التحول الفيزيائي.

## **7\. مقاييس التقييم المعتمدة (Evaluation Metrics)**

تُحسب المقاييس الإحصائية على ساعات النهار فقط (`clear_sky_kw >= 0.1 kW`):

* متوسط الخطأ المطلق:

```
MAE = (1 / N) × Σ | P_actual - P_pred |
```

* متوسط الخطأ المطلق المعاير منسوباً للسعة الاسمية للمحطة (المعيار الأساسي للمقارنة):

```
nMAE (%) = ( MAE / capacity_kwp ) × 100    [حيث capacity_kwp = 5.4 kWp]
```

* الجذر التربيعي لمتوسط مربعات الأخطاء:

```
RMSE = sqrt( (1 / N) × Σ ( P_actual - P_pred )^2 )
```

* مؤشر المهارة التنبؤية مقارنة بنموذج الثبات:

```
Skill Score = 1.0 - ( RMSE_model / RMSE_persistence )
```

## **8\. خوارزمية كاشف الأتربة والأعطال المصحح حرارياً (`solar_core/soiling.py`)**

**ضرورة التصحيح الحراري:**  
في البيئة الصحراوية لمدينة Alice Springs، تتسبب التقلبات المناخية بين الصيف والشتاء في تباين ذاتي لنسبة الأداء التقليدية (`PR`) لمحطة نظيفة بالكامل بمقدار 7.8 إلى 7.9 نقطة مئوية (تنخفض إلى 0.869 في يناير وترتفع إلى 0.948 في يوليو). هذا الانحراف الحراري يبلغ ضعفين ونصف حجم الفقد التراكمي للغبار خلال أسبوعين (\~3%)، مما يجعل أي كاشف اتساخ غير مصحح حرارياً فاقداً للقيمة الهندسية ومصدراً لإنذارات خاطئة.

**معادلة نسبة الأداء المصححة حرارياً اليومية (IEC 61724-1):**

```
PR_tc = Σ P_actual_kw / Σ [ capacity_kwp × (G_POA / 1000.0) × ( 1.0 + gamma × (T_module - 25.0) ) ]
```

حيث يُحسب المجموع للساعات التشغيلية المستقرة في اليوم المنقضي، وتكون `gamma = -0.004 /°C`.

**مراحل المعالجة اليومية الست:**

1. **فلترة الاستقرار وقص العاكس (`clip_margin = 0.01`):** اعتماد الساعات التي تحمل وسم الجودة الصافي فقط (`quality_flag == 'ok'` وفق سياسة `SOILING_FLAGS` في IEC 61724-1)، وتحقق إشعاعاً مائلاً `G_POA >= 500 W/m²` وإنتاجاً فعلياً دون هامش القص النسبي `power_kw < inverter_ac_cap_kw × (1.0 - 0.01)` (أي `< 4.95 kW` لمحطة `5.0 kW` مع حفظ حيادية القياس MR6/MR7)، بشرط توفر **4 ساعات صالحة على الأقل** في اليوم؛ وإلا يُسجل اليوم كغير صالح إحصائياً (`pr_tc = NaN`).  
2. **حساب القيمة اليومية:** حساب `PR_tc` لليوم من مجموع الساعات الصالحة، مع رصد وجود أي ساعة موسومة بـ `fault_suspect` كدليل عطل يومي (`has_fault_flag`).  
3. **التنعيم الزمني (`pr_smooth`):** حساب الوسيط المتحرك عبر نافذة تقويمية لآخر 7 أيام (`[d - 6d, d]`) لعزل التشتت السحابي دون سحب قراءات ما قبل الفجوات الطويلة.  
4. **بوابة البداية الباردة والمرجع النظيف المقيد (`Cold Start & Relative Ref Floor`):**
   * **قيد البداية الباردة (`Cold Start < 14 valid days`):** قبل تراكم 14 يوماً صالحاً خالياً من الأعطال (عند غياب `baseline_ref` مسبق)، تبقى `is_baseline_ready = False` وتصدر القيم `ref_pr = NaN` و `soiling_loss_pct = NaN` و `status = None` دون أي أرقام وهمية (`0.0 / OK`)؛ ويَتخطى `soiling_job` الحفظ في `plant_health_daily` بينما يسجل `forecast_job` عدم توفر الاتساخ عبر `validation_flags = 'soiling_unavailable'`.  
   * **قيد عدم الانجراف النسبي (`Relative Floor`):** بعد تأسيس المرجع الأولي من أول 14 يوماً نظيفاً (`established_baseline_ref`)، يُقيد المرجع في أي فترة بـ:

```
ref_t >= established_baseline_ref × ( 1.0 - 0.015 )
```

(حظر هبوط المرجع بأكثر من 1.5% دون المرجع الأولي للمحطة مع الحفاظ على استقلالية المقياس MR7 عند ضرب السلسلة في 0.9 أو 1.1).  
5\. **حساب نسبة فقد الاتساخ وتحديد الحالة التشغيلية:**

```
soiling_loss_pct = clip( ( 1.0 - (pr_smooth / ref_pr) ) × 100.0, 0.0, 100.0 )
```

* `soiling_loss_pct < 2.0%` ⬅️ الحالة **`OK`** (طبيعي \- الألواح نظيفة).  
* `2.0% <= soiling_loss_pct < 4.0%` ⬅️ الحالة **`WATCH`** (مراقبة \- بدء تراكم الغبار).  
* `soiling_loss_pct >= 4.0%` ⬅️ الحالة **`CLEAN`** (تنظيف \- تراكم يستوجب الغسيل).  
6. **كشف التعافي السببي والأعطال الكهربائية (`Strictly Causal 2-Valid-Day Recovery`):**  
* **حدث التعافي (`recovery`):** خوارزمية سببية صارمة بلا استشراف للمستقبل؛ يترشح اليوم للتعافي عند قفزة نسبية `(pr_cur - median_prior_3) / ref_pr >= +0.02` (`+2.0%` نسبية أثناء وجود اتساخ)، ولا يُعتمد الحدث (`is_recovery_event = True`, `event = 'recovery'`) إلا في اليوم الصالح التالي إذا احتفظ بما لا يقل عن **50%** من المكسب (`pr_next >= base_pr + 0.5 × (cand_pr - base_pr)`) — مما يرفض ارتفاعات اليوم الواحد العابرة ويعيد تأسيس الفترة النظيفة فوراً عند الغسيل الفعلي.  
* **اشتباه عطل فني (`fault_suspect`):** رصد وسم `quality_flag == 'fault_suspect'` أو هبوط نسبي مفاجئ لقيمة `PR_tc` اليومية بأكثر من **`10.0%`** مقارنة بمتوسط الأيام الثلاثة الصالحة السابقة؛ وتُعزل أيام الأعطال تماماً عن تحديث `pr_smooth` و `ref_pr` وحالة التعافي مع تسجيل وسم `fault_suspect` وتنبيه فوري.

# **5\. العقود البرمجية الصارمة وهيكل البيانات والتخاطب (Software Contracts)**

## **أ. عقد مصفوفة الميزات المغلق (`FEATURE_COLUMNS`)**

تم إغلاق ترتيب ومسميات أعمدة الميزات في الحزمة `packages/solar_core/features.py` ولا يجوز تعديلها إلا بتحديث رسمي لمعمارية النظام واختبارات التطابق الذهبي.

| الترتيب | اسم العمود | الوصف والوحدة الهندسية | قيد الرتابة في M3 (monotone\_constraints) |
| ----: | ----- | ----: | ----: |
| 1 | `ghi_wm2` | الإشعاع الشمسي الأفقي الكلي المتوقع من الطقس (W/m²) | `+1` |
| 2 | `dni_wm2` | الإشعاع المباشر الطبيعي المتوقع من الطقس (W/m²) | `+1` |
| 3 | `dhi_wm2` | الإشعاع المشتت الأفقي المتوقع من الطقس (W/m²) | `0` |
| 4 | `poa_clear_wm2` | الإشعاع المائل للسماء الصافية المحسوب فيزيائياً من `pvlib` (W/m²) | `0` |
| 5 | `clear_sky_pu` | القدرة الاسمية المعايرة للسماء الصافية منسوبةً للسعة الاسمية (`clear_sky_kw / capacity_kwp`, pu) | `0` |
| 6 | `kc` | مؤشر صفاء السماء المحسوب (`ghi_wm2 / clear_sky_ghi_wm2`) | `+1` |
| 7 | `cloud_cover` | نسبة تغطية السحب الإجمالية في الغلاف الجوي (0 \- 100%) | `-1` |
| 8 | `temp_air_c` | درجة حرارة الهواء المتوقعة على ارتفاع مترين (°C) | `-1` |
| 9 | `temp_module_c` | درجة حرارة الألواح المقدرة بنموذج Faiman الحراري (°C) | `-1` |
| 10 | `wind_ms` | سرعة الرياح المتوقعة على ارتفاع 10 أمتار (m/s) | `0` |
| 11 | `solar_elevation` | زاوية ارتفاع مسار الشمس فوق الأفق (درجات) | `0` |
| 12 | `solar_azimuth` | زاوية السمت الشمسي بالنسبة للشمال الحقيقي (درجات) | `0` |
| 13 | `hour_sin` | التحويل الدائري للجيب لساعة اليوم `sin(2 × π × hour / 24)` | `0` |
| 14 | `hour_cos` | التحويل الدائري لجيب التمام لساعة اليوم `cos(2 × π × hour / 24)` | `0` |
| 15 | `doy_sin` | التحويل الدائري للجيب لرقم اليوم في السنة `sin(2 × π × doy / 365.25)` | `0` |
| 16 | `doy_cos` | التحويل الدائري لجيب التمام لرقم اليوم في السنة `cos(2 × π × doy / 365.25)` | `0` |

*(في تجارب النماذج التسلسلية المتقدمة التي توظف ميزات التأخر الزمني، يُسمح بإضافة المتغيرين `lag_24h_kw` و `rolling_7d_kw` مع توثيق ذلك في ملف `metadata.json` الخاص بالإصدار).*

## **ب. عقد المفتش الفيزيائي وقواعد الحماية (`solar_core/validator.py`)**

يستقبل المفتش القيمة المتوقعة الأولية `raw_model_kw` وسقف السماء الصافية `clear_sky_kw` وحالة الليل `is_night`، ويخضعها لفحص صارم وفق القواعد التالية، مع تسجيل حالة التدخل `guardrail_activated` واسم القاعدة في سجلات النظام:

* **H1 (الصلاحية الرقمية \- Not NaN / Finite):** رفض القيمة غير المنتهية (`Inf`) أو الفارغة (`NaN`) وتحويل حالة التنبؤ إلى المسار البديل `fallback_used = True` (أو إعادتها إلى الصفر ليلاً والنموذج المرجعي نهاراً)، مع وسم السجل بـ `rule_hit = 'H1_NAN_OR_INF'`.  
* **H2 (قيد التصفير الليلي الصارم \- Night Zeroing):** عند تحقق شرط الليل فيزيائياً (`is_night == True`) ووجود توقع غير صفري (`raw_model_kw != 0.0`)، يتم إجبار القيمة النهائية على الصفر المطلق:

```
final_kw = 0.0
```

وتُسجل `guardrail_activated = True` (إذا تجاوز التوقع المبدئي عتبة الضوضاء 0.01 kW) مع تدوين `rule_hit = 'H2_NIGHT_ZERO'`.

* **H3 (منع القيم السالبة \- Non-Negativity):** في حال أصدر النموذج قيمة سالبة (`raw_model_kw < 0.0`)، يتم قص القيمة إلى الصفر:

```
final_kw = 0.0
```

وتُسجل `guardrail_activated = True` و `rule_hit = 'H3_NEGATIVE_CLIP'`.

* **H4 (سقف إشعاع السماء الصافية \- Clear-Sky Ceiling):** إذا تجاوز التنبؤ السقف الفيزيائي المسموح به شاملاً هامش تعزيز السحب (`raw_model_kw > 1.25 × clear_sky_kw`)، يتم قصه إلى السقف الأعلى:

```
final_kw = 1.25 × clear_sky_kw
```

وتُسجل `guardrail_activated = True` و `rule_hit = 'H4_CLEAR_SKY_CAP'`.

* **H5 (سقف القدرة المادية للألواح والعاكس \- Nameplate / Inverter Capacity Cap):** إذا تجاوزت القيمة سعة العاكس القصوى (`inverter_max_kw = 5.0 kW`) أو سعة الألواح (`capacity_kwp = 5.4 kWp`)، يتم تقييدها إلى السقف الحاكم:

```
final_kw = min( inverter_max_kw, final_kw )
```

وتُسجل `guardrail_activated = True` و `rule_hit = 'H5_CAPACITY_CAP'`.

* **S1 (قاعدة الشك الفيزيائي الناعمة \- Soft Suspicion Rule):** عند وجود سماء صافية تماماً نهاراً (`clear_sky_pu >= 0.35` ونسبة غيوم `cloud_cover < 20%`) مع هبوط التنبؤ إلى مستوى غير مبرر (`final_kw < 0.15 × clear_sky_kw`):  
  **لا تُعدل القيمة التنبؤية برمجياً** بل تبقى كما هي (`final_kw = raw_model_kw`)، ولكن يُوسم السجل بـ `rule_hit = 'S1_LOW_CLEAR_DAY_WARN'` لإبلاغ مهندسي المراقبة.  
* **معايير مراقبة انحراف النموذج (Model Health Drift Alert):**  
  تُحسب نسبة الساعات النهارية التي فُعلت فيها حواجز الحماية الفيزيائية (`guardrail_activated == True`) أسبوعياً:  
  * تجاوز **5%**: تسجيل تحذير تشغيلي (`WARNING`).  
  * تجاوز **15%**: تسجيل إنذار حرج (`CRITICAL`) في جدول `alerts` يفرض مراجعة أوزان النموذج وإعادة التدريب.

## **ج. عقد قاعدة البيانات العلائقية (`PostgreSQL Schema` — 6 جداول)**

يتم إنشاء الجداول الستة عبر ملف البنية `db/init/01_schema.sql`، وتعتمد كافة عمليات التخزين على صياغة `INSERT ... ON CONFLICT (...) DO UPDATE` لضمان استقرار العمليات المتكررة (Idempotency):

1. **جدول تعريف المحطات (`plants`):**

```sql
CREATE TABLE IF NOT EXISTS plants (
    plant_id            VARCHAR(32)      NOT NULL,
    name                TEXT             NOT NULL,
    lat                 DOUBLE PRECISION NOT NULL,
    lon                 DOUBLE PRECISION NOT NULL,
    elevation_m         DOUBLE PRECISION NOT NULL,
    tz                  VARCHAR(64)      NOT NULL,
    capacity_kwp        DOUBLE PRECISION NOT NULL,
    inverter_ac_cap_kw  DOUBLE PRECISION NOT NULL,
    tilt_deg            DOUBLE PRECISION NOT NULL,
    azimuth_deg         DOUBLE PRECISION NOT NULL,
    gamma               DOUBLE PRECISION NOT NULL,
    calibration_factor  DOUBLE PRECISION NOT NULL,
    ref_temp_c          DOUBLE PRECISION NOT NULL,
    night_threshold_kw  DOUBLE PRECISION NOT NULL,
    CONSTRAINT pk_plants PRIMARY KEY (plant_id),
    CONSTRAINT ck_plants_capacity_kwp CHECK (capacity_kwp > 0),
    CONSTRAINT ck_plants_inverter_ac_cap_kw CHECK (inverter_ac_cap_kw > 0),
    CONSTRAINT ck_plants_capacity_exceeds_inverter CHECK (capacity_kwp > inverter_ac_cap_kw),
    CONSTRAINT ck_plants_tilt_deg CHECK (tilt_deg BETWEEN 0 AND 90),
    CONSTRAINT ck_plants_azimuth_deg CHECK (azimuth_deg >= 0 AND azimuth_deg < 360)
);
```

2. **جدول القياسات الفعلية للمحطة (`measurements`):**

```sql
CREATE TABLE IF NOT EXISTS measurements (
    plant_id        VARCHAR(32)      NOT NULL,
    ts_utc          TIMESTAMPTZ      NOT NULL,
    ghi_wm2         DOUBLE PRECISION,
    poa_wm2         DOUBLE PRECISION,
    temp_air_c      DOUBLE PRECISION,
    temp_module_c   DOUBLE PRECISION,
    wind_speed_ms   DOUBLE PRECISION,
    power_kw        DOUBLE PRECISION,
    quality_flag    VARCHAR(32)      NOT NULL,
    CONSTRAINT pk_measurements PRIMARY KEY (plant_id, ts_utc),
    CONSTRAINT fk_measurements_plant FOREIGN KEY (plant_id) REFERENCES plants (plant_id),
    CONSTRAINT ck_measurements_quality_flag CHECK (
        quality_flag IN ('ok', 'interpolated', 'missing', 'fault_suspect', 'out_of_range')
    )
);
```

3. **جدول بيانات الطقس المتوقعة (`weather_forecast`):**

```sql
CREATE TABLE IF NOT EXISTS weather_forecast (
    plant_id         VARCHAR(32)      NOT NULL,
    issued_at        TIMESTAMPTZ      NOT NULL,
    ts_utc           TIMESTAMPTZ      NOT NULL,
    ghi_wm2          DOUBLE PRECISION NOT NULL,
    dni_wm2          DOUBLE PRECISION NOT NULL,
    dhi_wm2          DOUBLE PRECISION NOT NULL,
    poa_wm2          DOUBLE PRECISION,
    temp_air_c       DOUBLE PRECISION NOT NULL,
    wind_speed_ms    DOUBLE PRECISION NOT NULL,
    cloud_cover_pct  DOUBLE PRECISION NOT NULL,
    CONSTRAINT pk_weather_forecast PRIMARY KEY (plant_id, issued_at, ts_utc),
    CONSTRAINT fk_weather_forecast_plant FOREIGN KEY (plant_id) REFERENCES plants (plant_id),
    CONSTRAINT ck_weather_forecast_cloud_cover_pct CHECK (cloud_cover_pct BETWEEN 0 AND 100)
);
```

4. **جدول التنبؤات التشغيلية المزدوجة (`predictions`):**

```sql
CREATE TABLE IF NOT EXISTS predictions (
    plant_id            VARCHAR(32)      NOT NULL,
    ts_utc              TIMESTAMPTZ      NOT NULL,
    issued_at           TIMESTAMPTZ      NOT NULL,
    clear_sky_kw        DOUBLE PRECISION NOT NULL,
    raw_pred_kw         DOUBLE PRECISION NOT NULL,
    validated_pred_kw   DOUBLE PRECISION NOT NULL,
    validation_flags    TEXT,
    model_version       VARCHAR(32)      NOT NULL,
    core_version        TEXT             NOT NULL,
    guardrail_activated BOOLEAN          NOT NULL DEFAULT FALSE,
    rule_hit            TEXT,
    fallback_used       BOOLEAN          NOT NULL DEFAULT FALSE,
    CONSTRAINT pk_predictions PRIMARY KEY (plant_id, ts_utc, issued_at, model_version),
    CONSTRAINT fk_predictions_plant FOREIGN KEY (plant_id) REFERENCES plants (plant_id),
    CONSTRAINT ck_predictions_clear_sky_kw CHECK (clear_sky_kw >= 0),
    CONSTRAINT ck_predictions_validated_pred_kw CHECK (validated_pred_kw >= 0)
);
```

5. **جدول التقييم اليومي لصحة المحطة والاتساخ (`plant_health_daily`):**

```sql
CREATE TABLE IF NOT EXISTS plant_health_daily (
    plant_id           VARCHAR(32)      NOT NULL,
    date_utc           DATE             NOT NULL,
    pr_tc              DOUBLE PRECISION,
    pr_smooth          DOUBLE PRECISION,
    ref_pr             DOUBLE PRECISION,
    soiling_loss_pct   DOUBLE PRECISION NOT NULL,
    status             VARCHAR(32)      NOT NULL,
    is_recovery_event  BOOLEAN          NOT NULL DEFAULT FALSE,
    event              TEXT,
    CONSTRAINT pk_plant_health_daily PRIMARY KEY (plant_id, date_utc),
    CONSTRAINT fk_plant_health_daily_plant FOREIGN KEY (plant_id) REFERENCES plants (plant_id),
    CONSTRAINT ck_plant_health_daily_soiling_loss_pct CHECK (soiling_loss_pct BETWEEN 0 AND 100),
    CONSTRAINT ck_plant_health_daily_status CHECK (
        status IN ('OK', 'WATCH', 'CLEAN')
    )
);
```

6. **جدول التنبيهات التشغيلية والإنذارات (`alerts`):**

```sql
CREATE TABLE IF NOT EXISTS alerts (
    id              SERIAL           NOT NULL,
    plant_id        VARCHAR(32)      NOT NULL,
    ts_utc          TIMESTAMPTZ      NOT NULL,
    rule_type       TEXT             NOT NULL,
    severity        VARCHAR(32)      NOT NULL,
    message         TEXT             NOT NULL,
    acknowledged    BOOLEAN          NOT NULL DEFAULT FALSE,
    CONSTRAINT pk_alerts PRIMARY KEY (id),
    CONSTRAINT fk_alerts_plant FOREIGN KEY (plant_id) REFERENCES plants (plant_id),
    CONSTRAINT ck_alerts_severity CHECK (severity IN ('INFO', 'WARNING', 'CRITICAL'))
);
```

## **د. عقد الواجهة البرمجية الخلفية (`docs/openapi.json` — 8 المسارات التشغيلية)**

* **حوكمة العقد في CI:** يقوم خط الاختبار في GitHub Actions ببناء مواصفة تطبيق FastAPI ومقارنتها حرفياً مع الملف المعتمد `docs/openapi.json`. أي تعديل غير متطابق يؤدي إلى إيقاف الدمج الفوري.  
* **المرجع الزمني الآلي `MAX(ts_utc)`:** عند عدم تمرير بارامتر تاريخ محدد في استعلامات الواجهة، يمتنع النظام عن استخدام تاريخ السيرفر المباشر لتفادي فجوة البيانات التاريخية، ويعتمد تلقائياً تاريخ آخر قياس مسجل للمحطة:

```
SELECT MAX(ts_utc) FROM measurements WHERE plant_id = :plant_id;
```

**المسارات البرمجية الثمانية المعتمدة (The 8 Endpoints):**

1. `GET /api/v1/health`: استعلام الحالة التقنية للمنظومة والتحقق من اتصال قاعدة البيانات ونسخة المحرك الفيزيائي ووضع المحاكاة:

```
{ "status": "ok", "mock_mode": false, "core_version": "1.1.0" }
```

2. `GET /api/v1/plants`: استعراض قائمة المحطات وإعداداتها الهندسية والفيزيائية المسجلة.  
3. `GET /api/v1/plants/{id}/forecast?date=YYYY-MM-DD`: إرجاع تفاصيل التنبؤ الساعي (24 نقطة) لليوم المطلوب، متضمناً `predicted_kw` (القيمة النهائية المعتمدة)، و `raw_model_kw`، و `clear_sky_kw`، ومؤشرات تدخل الحارس الفيزيائي، إضافة إلى ملخص الإنتاج اليومي المتوقع `total_kwh` وذروة الإنتاج `peak_kw`.  
4. `GET /api/v1/plants/{id}/measurements?date=YYYY-MM-DD`: استرجاع القياسات الفعلية الساعية للمحطة (`power_kw`, `poa_wm2`, `temp_module_c`, `quality_flag`) لتمكين لوحة التحكم من رسم منحنيات المقارنة بين الواقع والتوقع.  
5. `GET /api/v1/plants/{id}/health?days=30`: استرجاع السلسلة الزمنية التاريخية لتقييم كفاءة الألواح والاتساخ لمتابعة منحنى انحدار مؤشر الأداء `pr_smooth` ونسب الفقد ومؤشرات الغسيل والأعطال.  
6. `GET /api/v1/plants/{id}/alerts?limit=20`: جلب أحدث التنبيهات التشغيلية مرتبة عكسياً حسب وقت الحدوث ومصنفة بحسب النوع ومستوى الخطورة.  
7. `GET /api/v1/plants/{id}/model-health?days=7`: تزويد لوحة مراقبة النموذج بإحصائيات التدخل الفيزيائي الأسبوعي، ومعدل الخطأ اليومي `last_day_nmae_pct`، ومقارنة إجمالي الطاقة المتوقعة قبل وبعد الحارس الفيزيائي.  
8. `POST /api/v1/plants/{id}/measurements`: مسار تشغيلي محمي ومخصص لمهمة إعادة البث `replay_job`، يستقبل مصفوفة القياسات الساعية ويقوم بإدراجها في قاعدة البيانات بالاعتماد على دالة المستودع المشتركة `repository.upsert_measurements`.

# **6\. بوابات الجودة واختبارات التحول الفيزيائي (Quality Gates & Metamorphic Testing MR1–MR8)**

## **فلسفة ومنهجية الفحص الميتا-مورفي (T.Y. Chen Methodology)**

في أنظمة التنبؤ المستقبلية، يتعذر التحقق من صحة المخرجات عبر المقارنة مع إجابة مرجعية فورية لعدم توفر قراءات الغد أثناء الفحص. كما أن تحقيق خطأ مطلق منخفض (`MAE`) على عينة اختبار ثابتة لا يعني بالضرورة استيعاب الموديل للقوانين الطبيعية، فقد يكون مجرد حفظ سطحي للبيانات.

تعتمد اختبارات التحول الفيزيائي (Metamorphic Testing) على تطبيق تحويلات فيزيائية محددة على مئات السجلات النهارية المأخوذة من فصول مناخية مختلفة، ومراقبة سلوك النموذج للتحقق من اتساق استجابته مع المبادئ العلمية المستقرة.

## **شرط فحص النموذج العاري (Naked Model Requirement)**

تُطبق الاختبارات من `MR1` إلى `MR6` مباشرة على مخرجات النموذج العارية:

```
raw_model_kw = predict_ratio(model, X) × clear_sky_kw
```

دون تمريرها على وحدة الحماية الفيزيائية `validator.py`. الهدف الهندسي من هذا العزل هو كشف أي خلل مفاهيمي أو انحراف بنيوي داخل أوزان الموديل ذاته، ومنع اتخاذ حارس الجودة كغطاء يخفي ضعف التعلم الرياضي للنموذج.

## **معيار الترقية والاعتماد (`Promotion Gate`)**

يشترط سكريبت اعتماد النماذج `python -m ml.promote` اجتياز النموذج لنسبة نجاح **لا تقل عن 95%** في كل علاقة من العلاقات الميتا-مورفية الثمانية كشرط مسبق لنقله وتثبيته في المسار الإنتاجي المعتمد `models/ACTIVE`.

## **جدول العلاقات التحولية الثمانية (`MR1–MR8`)**

| الرمز | اسم الفحص والتحويل الفيزيائي | العلاقة الرياضية المتوقعة ومثال الإسناد | الخلل الهندسي الذي يكشفه الفحص |
| ----- | ----: | ----- | ----: |
| **MR1** | **رتابة الإشعاع الشمسي**زيادة الإشعاع الأفقي والمائل بمقدار `+100 W/m²` مع تثبيت درجات الحرارة والغيوم والتوقيت. | `P_pred(follow_up) >= P_pred(source) - 0.001 kW`الإنتاج المتوقع لا ينخفض إطلاقاً عند زيادة الطاقة الضوئية الساقطة. | يكشف النماذج المعيبة إحصائياً التي تفشل في تعلم الارتباط الطردي البديهي بين الإشعاع والطاقة. |
| **MR2** | **الإهلاك الحراري للسيليكون**رفع حرارة الهواء من 25°C إلى 45°C (+20°C في ظهيرة مشمسة G \= 800 W/m²) مع تثبيت الإشعاع. | `0.85 <= ( P_pred(45°C) / P_pred(25°C) ) <= 0.97`مثال: انخفاض التنبؤ من `4.1 kW` إلى `3.8 kW` بنسبة `0.927` يقع تماماً في النطاق الفيزيائي المتوافق مع معامل الفقد `gamma = -0.004 /°C`. | يكشف النماذج التي تنخدع بارتفاع حرارة الصيف المتزامن مع الإشعاع، فتتوقع زيادة الطاقة بالحرارة. |
| **MR3** | **توهين السحب للإشعاع**زيادة نسبة تغطية السحب بمقدار `+30%` مع تثبيت باقي المتغيرات الإشعاعية. | `P_pred(follow_up) <= P_pred(source) + 0.001 kW`الإنتاج المتوقع لا يرتفع مع تزايد كثافة السحب الحاجبة للضوء. | يكشف تشوهات التدريب والارتباطات العكسية الخاطئة لتأثير الغيوم في النماذج. |
| **MR4** | **ثبات الصفر الليلي**اختيار لحظات تكون فيها الشمس تحت الأفق (`is_night == True`) مع تغيير الحرارة والرياح عشوائياً. | `P_pred(follow_up) == 0.0 kW`ثبات التنبؤ عند الصفر المطلق بغض النظر عن مدخلات الطقس الأخرى. | يكشف تسرب الميزات الزمنية الخاطئة أو توليد طاقة وهمية في الظلام. |
| **MR5** | **حيادية التمثيل الزمني**تمرير نفس اللحظة بطابع التوقيت العالمي المنسق (`2024-06-21T03:00:00Z`) وبالتوقيت المحلي للمحطة (`2024-06-21T12:30:00+09:30`). | `| P_pred(UTC) - P_pred(Local) | < 1e-9 kW`تطابق المخرجات تطابقاً تاماً بصرف النظر عن تنسيق المنطقة الزمنية. | يكشف أخطاء معالجة التوقيت أو حساب زوايا مسار الشمس الناتجة عن تباين المناطق الزمنية. |
| **MR6** | **خطية القياس مع سعة المحطة**مضاعفة السعة الاسمية للمحطة وسقف العاكس في الإعدادات (`capacity_kwp × 2`). | `P_pred(2 × capacity) == 2.0 × P_pred(capacity)`تضاعف التنبؤ خطياً بتضاعف حجم المصفوفة الشمسية. | يكشف وجود أرقام صلبة ثابتة (Hardcoded values) تخص محطة 5.4 kW تعيق تعميم المنظومة لمحطات أخرى. |
| **MR7** | **حيادية كاشف الاتساخ للمقياس**ضرب سلسلة الإنتاج الفعلي الساعية للمحطة بالكامل في معامل ثابت (مثلاً `0.9`). | `soiling_loss_pct(0.9 × P) == soiling_loss_pct(P)`تطابق نسبة الفقد والحالة التشغيلية لتغير المرجع بنفس النسبة. | يكشف الاعتماد الخاطئ لخوارزمية الاتساخ على قيم الكيلوواط المطلقة بدلاً من النسبة المرجعية المصححة. |
| **MR8** | **حساسية كاشف الاتساخ للمعدل**مضاعفة معدل حقن الأتربة اليومي بالمحاكاة من `0.15%/day` إلى `0.30%/day` على نفس السلسلة. | `t_alert(high_rate) <= t_alert(low_rate)`ظهور إنذارات المراقبة والتنظيف في يوم أسبق أو مساوٍ لمعدل الاتساخ الأقل. | يكشف تبلد خوارزمية التنعيم أو عدم استجابة كاشف الأتربة لوتيرة التراكم المتسارعة. |

# **7\. القرارات الهندسية السبعة الحاسمة وخارطة المستودع**

## **القرارات الهندسية السبعة الحاسمة (The 7 Critical Engineering Fixes)**

1. **معالجة نقطة الانفصال الحسابي للإشعاع المنخفض (Low-Irradiance Singularity Fix):**  
   اعتماد دالة الليل المزدوجة `is_night` (التي تتحقق من زاوية سمت الرأس الظاهرية `apparent_zenith >= 90.0°` أو القدرة النظرية `clear_sky_kw < 0.1 kW`) واستبعاد هذه الساعات من حسابات النسبة الهدف `r`، مع تدريب النموذج بوزن عينات تكاملي `sample_weight = clear_sky_kw ** 2` لحصر اهتمام الخوارزمية في الساعات ذات الأثر الإنتاجي الفعلي ومنع تشتتها بأخطاء الشروق والغروب.  
2. **ضبط الرتابة الفيزيائية والحد الحراري لضمان اجتياز `MR2`:**  
   تفعيل قيود الرتابة الصلبة (`monotone_constraints`) في خوارزمية XGBoost بفرض الاتجاه السلبي `-1` لدرجات الحرارة، مع إدماج معامل الفقد الحراري للسيليكون في معادلة سقف السماء الصافية لضمان تقليص القدرة المتوقعة بنسبة تتراوح بين 3% و 15% عند قفز درجات الحرارة بمقدار 20°C نهاراً.  
3. **معالجة غياب قراءات الرياح وحرارة الألواح عبر Faiman و Open-Meteo:**  
   تعويض حساس الرياح المعطل في محطة Site 14 بربط خط المعالجة آلياً مع بيانات سرعة الرياح التاريخية واللحظية من Open-Meteo (`wind_speed_10m`)، وتوظيف نموذج Faiman الفيزيائي لحساب حرارة سطح الخلية `temp_module_c` كبديل هندسي دقيق لحرارة الجو.  
4. **المعالجة الزمنية الدقيقة وتصحيح التجميع الساعي والمنتصف الشمسي (`Timezone Offset & Resampling`):**  
   تحويل قراءات محطة أستراليا ذات النطاق الزمني غير المتماثل (`UTC+09:30`) بطرح 9.5 ساعة للوصول إلى التوقيت العالمي UTC قبل البدء في تجميع القراءات الدقيقة ساعياً بالأمر `resample('1h', closed='right', label='right')` لمنع إزاحة البيانات بمقدار ساعة كاملة مقارنة بزوايا الشمس الحقيقية، مع مطابقة التسمية اليمينية `(t - 1h, t]` بإزاحة المنتصف الشمسي `HOURLY_LABEL_TO_CENTER = 30 min` افتراضياً داخل `solar_core.features.build_features`.  
5. **عزل تشبع العواكس وضمان عدم انجراف المرجع في كاشف الاتساخ:**  
   استبعاد الساعات التي تقترب فيها القدرة من سقف العاكس الكهربائي بالصيغة النسبية `power_kw >= inverter_ac_cap_kw × 0.99` (`DEFAULT_CLIP_MARGIN = 0.01`، أي `>= 4.95 kW` في Site 14) من حسابات مؤشر الأداء الحراري، مع إلزام المرجع بقيد عدم الانجراف النسبي `ref_t >= established_baseline_ref × 0.985` (نسبة `1.5%` دون المرجع الأولي للمحطة بدلاً من رقم مطلق ثابت) لحفظ حيادية المقياس `MR7` وتفادي تخفيض المرجع بعد عواصف الغبار المتبوعة بأمطار شحيحة.  
6. **الربط الديناميكي بين كاشف الاتساخ وتنبؤات الطاقة:**  
   تحديث مهمة التنبؤ اليومي `forecast_job` لتسحب آلياً نسبة الفقد المتراكم من جدول `plant_health_daily` وتضرب التوقع في معامل النظافة الحقيقي `(1.0 - soiling_loss_pct / 100.0)` قبل تمريره للحارس الفيزيائي لضمان محاكاة الواقع الميداني بدقة.  
7. **إلغاء التوقيت اللحظي المباشر واستخدام `MAX(ts_utc)` مع توحيد مسار الإدراج:**  
   حظر استخدام دوال التوقيت اللحظي للنظام (`NOW()` أو `CURRENT_DATE`) في استعلامات الواجهة البرمجية والمهام الخلفية واستبدالها بالقراءة العظمى المسجلة `MAX(ts_utc)` لتمكين النظام من إعادة بث واختبار البيانات التاريخية بسلاسة، مع توحيد عمليات الكتابة في جدول القياسات بين خط البيانات ومسار إعادة البث عبر دالة مستودع مشتركة وحيدة.

## **هيكل المستودع البرمجي الموحد (`solar-grid-ai/` Monorepo)**

```
solar-grid-ai/
├── Makefile
├── docker-compose.yml
├── README.md
├── plant_config.yaml
├── pyproject.toml
│
├── api/
│   ├── Dockerfile
│   └── src/
│       ├── main.py
│       ├── routers/
│       │   ├── health.py
│       │   ├── plants.py
│       │   ├── forecast.py
│       │   ├── measurements.py
│       │   ├── plant_health.py
│       │   ├── alerts.py
│       │   └── model_health.py
│       ├── services/
│       │   └── plant_service.py
│       └── repositories/
│           └── plant_repository.py
│
├── data_pipeline/
│   ├── Dockerfile
│   └── src/
│       ├── run_pipeline.py
│       ├── manifest.py
│       ├── adapter.py
│       ├── clean.py
│       ├── calibrate.py
│       ├── split.py
│       └── db_loader.py
│
├── db/
│   └── init/
│       ├── 01_schema.sql
│       └── 02_seed.sql
│
├── docs/
│   ├── openapi.json
│   ├── ADR/
│   └── diagrams/
│
├── ml_training/
│   └── src/
│       ├── train_m0.py
│       ├── train_m1.py
│       ├── train_m2.py
│       ├── train_m3.py
│       ├── train_m4.py
│       ├── evaluate.py
│       └── promote.py
│
├── models/
│   └── ACTIVE/
│       ├── model.json
│       └── metadata.json
│
├── packages/
│   └── solar_core/
│       ├── pyproject.toml
│       └── solar_core/
│           ├── __init__.py
│           ├── config.py
│           ├── physics.py
│           ├── features.py
│           ├── validator.py
│           ├── soiling.py
│           └── sim.py
│
├── tests/
│   ├── conftest.py
│   ├── golden_data/
│   ├── unit/
│   │   ├── test_physics.py
│   │   ├── test_validator.py
│   │   └── test_soiling.py
│   ├── metamorphic/
│   │   ├── test_mr1_irradiance.py
│   │   ├── test_mr2_thermal.py
│   │   ├── test_mr3_cloud.py
│   │   ├── test_mr4_night.py
│   │   ├── test_mr5_timezone.py
│   │   ├── test_mr6_capacity.py
│   │   ├── test_mr7_soiling_scale.py
│   │   └── test_mr8_soiling_rate.py
│   ├── contract/
│   │   └── test_openapi_contract.py
│   └── e2e/
│       └── test_full_pipeline.py
│
├── ui/
│   ├── Dockerfile
│   ├── package.json
│   ├── vite.config.js
│   └── src/
│       ├── App.jsx
│       ├── api.js
│       ├── components/
│       └── pages/
│           ├── DashboardPage.jsx
│           ├── PlantHealthPage.jsx
│           └── ModelHealthPage.jsx
│
└── worker/
    ├── Dockerfile
    └── src/
        ├── scheduler.py
        ├── replay_job.py
        ├── soiling_job.py
        └── forecast_job.py
```

## **هيكل مجلد المشاركة السحابية (`Solar-Grid-AI_Shared/` Google Drive)**

```
Solar-Grid-AI_Shared/
├── 01_Architecture_and_Specs/
│   ├── SG_Master_Spec_v1.1 (هذه الوثيقة)
│   ├── SG_Data_Spec (قاموس البيانات والهندسة)
│   ├── SolarGrid_Live_State (سجل التتبع اللحظي للمشروع)
│   ├── Solar-Grid_AI_Master_Brain (الميثاق المعماري)
│   ├── الوثيقة المرجعية الهندسية الشاملة
│   ├── دليل المذاكرة الكامل للمعمارية v1.1
│   └── الكتيب المصور للمعمارية
│
├── 02_Raw_Data_Vault/
│   ├── DKA_Site14_2023_Raw.csv
│   ├── DKA_Site14_2024_Raw.csv
│   ├── DKA_Site14_2025_Raw.csv
│   ├── OpenMeteo_AliceSprings_Historical.csv
│   └── SHA256SUMS.manifest
│
├── 03_Processed_Datasets/
│   ├── train_set.parquet
│   ├── val_set.parquet
│   └── test_locked_set.parquet
│
├── 04_Model_Registry/
│   ├── baseline_m0/
│   ├── candidate_m3_v1.1/
│   │   ├── model.json
│   │   ├── metadata.json
│   │   └── metamorphic_eval_report.json
│   └── ACTIVE_PRODUCTION/
│
└── 05_Presentations_and_Media/
    ├── System_Architecture_Diagrams/
    ├── UI_Screenshots/
    └── Project_Defense_Slides.pdf
```

