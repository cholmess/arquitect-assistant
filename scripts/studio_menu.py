"""Opens a tool from the menu, as a person does: «Herramientas» and then its name."""


def open_tool(page, name):
    toggle = page.get_by_role('button', name='Herramientas', exact=True)
    if toggle.get_attribute('aria-expanded') != 'true':
        toggle.click()
    page.get_by_role('navigation', name='Herramientas de trabajo').get_by_role('link', name=name, exact=True).click()
