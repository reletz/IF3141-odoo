def migrate(cr, version):
    """Convert terminal.coffee.cost.analysis from transient to persistent model."""
    cr.execute(
        "UPDATE ir_model SET transient = FALSE WHERE model = %s",
        ("terminal.coffee.cost.analysis",),
    )
