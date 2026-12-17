@router.get(
    "/sessions/{token}/result.pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def download_result_pdf(token: uuid.UUID, db: DB) -> Response:
    s = await _get_session(db, token)
    if s.status != "completed":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "result not ready")
    res = (await db.execute(
        select(ScreeningResult).where(ScreeningResult.session_id == s.id)
    )).scalar_one_or_none()
    if res is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "result not ready")

    # аудит экспорта медданных (Дополнение №1: action='export')
    db.add(AccessAudit(
        actor_user_id=s.user_id,
        patient_id=s.user_id or s.id,
        action="export",
        object_type="screening_results",
        object_id=str(res.id),
    ))
    await db.commit()

    # ML-пояснение: персонализированные рекомендации + вопросы к врачу.
    # generate_explanation сам прогоняет guardrails; при сбое API вернёт
    # детерминированный фолбэк — PDF всё равно соберётся.
    ml_out = generate_explanation(ScreeningInput(
        level=res.level,
        total_score=res.total_score,
        block_scores=res.block_scores,
        red_flag_codes=res.red_flag_codes,
        weights_version=res.weights_version,
    ))

    pdf_bytes = build_screening_pdf(
        level=res.level,
        total_score=res.total_score,
        block_scores=res.block_scores,
        red_flag_codes=res.red_flag_codes,
        created_at=(s.completed_at or res.created_at).strftime("%d.%m.%Y %H:%M UTC"),
        summary_human=ml_out.summary_human,
        questions_for_doctor=ml_out.questions_for_doctor,
        next_steps=ml_out.next_steps,
        disclaimer=ml_out.disclaimer,
    )
    filename = "revmaput-result.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )