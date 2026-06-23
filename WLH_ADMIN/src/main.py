import asyncio
import json

from wlh_agent.config import load_settings
from wlh_agent.core.observability import configure_logging
from wlh_agent.orchestration.phase1_workflow import Phase1Workflow
from wlh_agent.orchestration.phase2_workflow import Phase2Workflow
from wlh_agent.orchestration.phase3_workflow import Phase3Workflow


async def main_async():
    settings = load_settings()
    configure_logging(settings)

    enriched_plan_path = settings.output_dir / "enriched_learning_plan.json"

    if enriched_plan_path.exists():
        print("Found existing enriched_learning_plan.json — skipping Phase 1–3.")
        with enriched_plan_path.open(encoding="utf-8") as f:
            enriched_plan = json.load(f)
        print(f"Loaded enriched plan: {len(enriched_plan.get('daily_lessons', []))} lessons.")

    else:
        print("Step 1: Extracting transcripts from DOCX files...")
        p1 = await Phase1Workflow(settings).run(interactive_focus=True)
        print(f"Extracted {len(p1.transcripts)} transcripts.")
        for t in p1.transcripts:
            print(f"  - {t['file_name']} ({t['speaker_name']})")
        print("Step 2: topic_extraction_agent completed.")
        print("Step 3: learning_planner_agent completed.")

        print("\nStep 4: Running knowledge_enrichment_agent...")
        print("  Fetching GFG + MS Learn + Wikipedia and extracting transcript depth...")
        p3 = await Phase3Workflow(settings).run(
            learning_plan=p1.learning_plan,
            transcript_text=p1.raw_transcript,
            transcripts=p1.transcripts,
            extracted_topics=p1.extracted_topics,
        )
        enriched_plan = p3.enriched_plan
        print(f"  Enriched {len(enriched_plan['daily_lessons'])} lessons.")
        for lesson in enriched_plan["daily_lessons"]:
            wc = len(lesson.get("deep_content", "").split())
            res = len(lesson.get("real_resources", []))
            print(f"  Day {lesson['day']}: {wc} words extracted, {res} resource(s)")
            for r in lesson.get("real_resources", []):
                print(f"    [{r.get('source')}] {r.get('url')}")

    print("\nStep 5: Running email_generation_agent...")
    p2 = await Phase2Workflow(settings).run(enriched_plan)
    print(f"Generated {len(p2.generated_emails)} emails.")
    print(f"Session ID: {p2.session_id}")
    for email in p2.generated_emails:
        wc = len(email.get("email_content", "").split())
        print(f"  Day {email['day']}: {email['title']} ({wc} words)")

    print(f"\nArtifacts: {settings.output_dir}")
    print(f"Database:  {settings.database_file}")
    print("\nDone.")


def main():
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
