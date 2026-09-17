# -*- coding: utf-8 -*-
import os
import json
import logging
from time import sleep
from werkzeug.exceptions import BadRequest, InternalServerError
from bartendro import app, db
from flask import Flask, request, Response
from spectree import Response as Spec
from bartendro.spec import api
from bartendro.auth import staff_required
from bartendro.schema import (Ok, LiquidLevel, LiquidLevelState,
                              LevelSet, LevelsSet)

log = logging.getLogger('bartendro')

@app.route('/ws/liquidlevel')
@staff_required
@api.validate(resp=Spec(HTTP_200=LiquidLevelState))
def ws_liquidlevel():
    """Per-dispenser calibration: the two thresholds and the live reading.

    The old Jinja page read these server-side while rendering, so there was
    never a web service for it. Calibrating from the new UI needs one.

    A dispenser that will not answer reports nulls rather than failing the
    whole request: one dead sensor should not hide the other fourteen.
    """

    driver = app.driver
    driver.update_liquid_levels()

    dispensers = []
    for disp in range(driver.count()):
        if not driver.has_dispenser(disp):
            continue
        try:
            low, out = driver.get_liquid_level_thresholds(disp)
            current = driver.get_liquid_level(disp)
        except (TypeError, ValueError):
            low = out = current = -1

        dispensers.append(LiquidLevel(
            id=disp + 1,
            low=low if low >= 0 else None,
            out=out if out >= 0 else None,
            current=current if current >= 0 else None,
        ))

    return LiquidLevelState(
        dispensers=dispensers,
        enabled=bool(getattr(app.options, 'use_liquid_level_sensors', False)),
    )


@app.route('/ws/liquidlevel/test/<int:disp>', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Ok))
def ws_liquidlevel_test(disp):
    low, out = app.driver.get_liquid_level_thresholds(disp)
    if low < 0 or out < 0: 
        log.error("Failed to read liquid level threshold from dispenser %d" % (disp + 1))
        raise InternalServerError
    app.mixer.liquid_level_test(disp, out)
    return Ok()

@app.route('/ws/liquidlevel/out/<int:disp>/set', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=LevelSet))
def ws_liquidlevel_out_set(disp):
    driver = app.driver
    if not driver.has_dispenser(disp):
        raise BadRequest

    if not driver.update_liquid_levels():
        log.error("Failed to update liquid level thresholds")
        raise InternalServerError
    sleep(.01)

    out = driver.get_liquid_level(disp)
    if out < 0: 
        log.error("Failed to read liquid level threshold from dispenser %d" % (disp + 1))
        raise InternalServerError

    low, dummy = driver.get_liquid_level_thresholds(disp)
    if low < 0 or dummy < 0: 
        log.error("Failed to read liquid level threshold from dispenser %d" % (disp + 1))
        raise InternalServerError

    driver.set_liquid_level_thresholds(disp, low, out)
    return LevelSet(level=out)

@app.route('/ws/liquidlevel/low/<int:disp>/set', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=LevelSet))
def ws_liquidlevel_low_set(disp):
    driver = app.driver
    if not driver.update_liquid_levels():
        log.error("Failed to update liquid level thresholds")
        raise InternalServerError
    sleep(.01)

    low = driver.get_liquid_level(disp)
    if low < 0: 
        log.error("Failed to read liquid level threshold from dispenser %d" % (disp + 1))
        raise InternalServerError

    dummy, out = driver.get_liquid_level_thresholds(disp)
    if dummy < 0 or out < 0: 
        log.error("Failed to read liquid level threshold from dispenser %d" % (disp + 1))
        raise InternalServerError

    driver.set_liquid_level_thresholds(disp, low, out)
    return LevelSet(level=low)


from random import randint

@app.route('/ws/liquidlevel/out/all/set', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=LevelsSet))
def ws_liquidlevel_out_all_set():
    driver = app.driver

    data = []
    for disp in range(driver.count()):
        if not driver.has_dispenser(disp):
            continue
        out = driver.get_liquid_level(disp)
        if out < 0: 
            log.error("Failed to read liquid level threshold from dispenser %d" % (disp + 1))
            raise InternalServerError

        low, dummy = driver.get_liquid_level_thresholds(disp)
        if low < 0 or dummy < 0: 
            log.error("Failed to read liquid level threshold from dispenser %d" % (disp + 1))
            raise InternalServerError

        driver.set_liquid_level_thresholds(disp, low, out)
        data.append(out)

    if not driver.update_liquid_levels():
        log.error("Failed to update liquid level thresholds")
        raise InternalServerError
    sleep(.01)

    return LevelsSet(levels=data)
@app.route('/ws/liquidlevel/low/all/set', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=LevelsSet))
def ws_liquidlevel_low_all_set():
    driver = app.driver

    data = []
    for disp in range(driver.count()):
        if not driver.has_dispenser(disp):
            continue
        low = driver.get_liquid_level(disp)
        if low < 0: 
            log.error("Failed to read liquid level threshold from dispenser %d" % (disp + 1))
            raise InternalServerError

        dummy, out = driver.get_liquid_level_thresholds(disp)
        if dummy < 0 or out < 0: 
            log.error("Failed to read liquid level threshold from dispenser %d" % (disp + 1))
            raise InternalServerError

        driver.set_liquid_level_thresholds(disp, low, out)
        data.append(low)

    if not driver.update_liquid_levels():
        log.error("Failed to update liquid level thresholds")
        raise InternalServerError
    sleep(.01)

    return LevelsSet(levels=data)