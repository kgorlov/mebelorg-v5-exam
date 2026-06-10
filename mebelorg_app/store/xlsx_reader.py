import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


MAIN_NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PACKAGE_REL_NS = 'http://schemas.openxmlformats.org/package/2006/relationships'
NS = {
    'a': MAIN_NS,
    'r': REL_NS,
    'm': PACKAGE_REL_NS,
}


def read_first_sheet(path):
    path = Path(path)
    with zipfile.ZipFile(path) as workbook:
        shared_strings = _read_shared_strings(workbook)
        sheet_path = _first_sheet_path(workbook)
        sheet = ET.fromstring(workbook.read(sheet_path))

    rows = []
    for row in sheet.findall('.//a:sheetData/a:row', NS):
        values = []
        for cell in row.findall('a:c', NS):
            index = _column_index(cell.get('r', 'A1'))
            while len(values) <= index:
                values.append('')
            values[index] = _cell_value(cell, shared_strings)
        if any(str(value).strip() for value in values):
            rows.append(values)
    return rows


def _read_shared_strings(workbook):
    if 'xl/sharedStrings.xml' not in workbook.namelist():
        return []
    root = ET.fromstring(workbook.read('xl/sharedStrings.xml'))
    strings = []
    for item in root.findall('a:si', NS):
        strings.append(''.join(text.text or '' for text in item.findall('.//a:t', NS)))
    return strings


def _first_sheet_path(workbook):
    book = ET.fromstring(workbook.read('xl/workbook.xml'))
    relationships = ET.fromstring(workbook.read('xl/_rels/workbook.xml.rels'))
    rel_map = {rel.get('Id'): rel.get('Target') for rel in relationships}
    first_sheet = book.find('a:sheets/a:sheet', NS)
    target = rel_map[first_sheet.get(f'{{{REL_NS}}}id')]
    if not target.startswith('xl/'):
        target = f'xl/{target}'
    return target


def _column_index(reference):
    letters = ''.join(char for char in reference if char.isalpha())
    index = 0
    for letter in letters:
        index = index * 26 + ord(letter.upper()) - ord('A') + 1
    return index - 1


def _cell_value(cell, shared_strings):
    cell_type = cell.get('t')
    value = cell.find('a:v', NS)
    if cell_type == 's':
        if value is None or value.text is None:
            return ''
        return shared_strings[int(value.text)]
    if cell_type == 'inlineStr':
        inline = cell.find('a:is', NS)
        if inline is None:
            return ''
        return ''.join(text.text or '' for text in inline.findall('.//a:t', NS))
    if value is None or value.text is None:
        return ''
    return value.text
