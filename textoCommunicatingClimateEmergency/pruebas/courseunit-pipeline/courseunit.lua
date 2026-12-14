--[[
courseunit.lua -- pandoc filter for the course-unit layout (courseunit.sty)

Markdown markers it understands:
  [Key words]{.keyword} at the very start of a paragraph -> \keyword{Key words}
      (a margin key word; the paragraph wraps around it)
  []{.icon} at the very start of a paragraph            -> \marginicon
      (the page pictogram in the outer margin)
  ::: box  ...  :::                                     -> \begin{cubox} ... \end{cubox}
      (grey box with green frame; lists and several paragraphs allowed)
  ::: {.box lines=4} works too; lines= is ignored by boxes.

Front matter built from the YAML header (all keys optional; no "cover" key = no cover):
  cover:
    authors, number, title, subtitle, unit-label, unit-title,
    faculty-1, faculty-2, logo, copyright
    (a value written as a YAML list is set as several lines)
  toc-unit: "Course Unit 1: Title"   (bold line at the top of the contents page)
  contents: true                      (print the contents page; default true)
]]

local function latex(inlines)
  if not inlines then return "" end
  local doc = pandoc.Pandoc({ pandoc.Plain(inlines) })
  local out = pandoc.write(doc, "latex")
  return (out:gsub("%s+$", ""))
end

local function meta_latex(v)
  if v == nil then return "" end
  if type(v) == "string" then return v end
  if v.t == "MetaList" or pandoc.utils.type(v) == "List" then  -- list = lines joined by \\
    local parts = {}
    for _, item in ipairs(v) do parts[#parts + 1] = meta_latex(item) end
    return table.concat(parts, "\\\\")
  end
  if v.t == "MetaInlines" or pandoc.utils.type(v) == "Inlines" then return latex(v) end
  if v.t == "MetaBlocks" or pandoc.utils.type(v) == "Blocks" then
    return (pandoc.write(pandoc.Pandoc(v), "latex"):gsub("%s+$", ""))
  end
  return pandoc.utils.stringify(v)
end

local function is_span(el, class)
  return el and el.t == "Span" and el.classes:includes(class)
end

-- strip leading spaces/softbreaks from an inline list
local function lstrip(inlines)
  while #inlines > 0 and (inlines[1].t == "Space" or inlines[1].t == "SoftBreak") do
    inlines:remove(1)
  end
  return inlines
end

function Para(el)
  local first = el.content[1]
  if is_span(first, "keyword") then
    local rest = pandoc.Inlines(el.content)
    rest:remove(1)
    local opt = first.attributes["lines"] and ("[" .. first.attributes["lines"] .. "]") or ""
    return {
      pandoc.RawBlock("latex", "\\keyword" .. opt .. "{" .. latex(first.content) .. "}"),
      pandoc.Para(lstrip(rest)),
    }
  end
  if is_span(first, "icon") then
    local rest = pandoc.Inlines(el.content)
    rest:remove(1)
    rest = lstrip(rest)
    rest:insert(1, pandoc.RawInline("latex", "\\marginicon{}"))
    return pandoc.Para(rest)
  end
end

function Div(el)
  if el.classes:includes("box") then
    local blocks = pandoc.Blocks({ pandoc.RawBlock("latex", "\\begin{cubox}") })
    blocks:extend(el.content)
    blocks:insert(pandoc.RawBlock("latex", "\\end{cubox}"))
    return blocks
  end
end

function Pandoc(doc)
  local m = doc.meta
  local front = pandoc.Blocks({})
  local c = m["cover"]
  if c then
    local function f(k) return meta_latex(c[k]) end
    front:insert(pandoc.RawBlock("latex", string.format(
      "\\makecover{%s}{%s}{%s}{%s}{%s}{%s}{%s}{%s}{%s}",
      f("authors"), f("number"), f("title"), f("subtitle"),
      f("unit-label"), f("unit-title"), f("faculty-1"), f("faculty-2"), f("logo"))))
    local cr = f("copyright")
    front:insert(pandoc.RawBlock("latex",
      "\\thispagestyle{empty}\\null\\vfill\n{\\fontsize{8}{16}\\selectfont\\noindent " .. cr ..
      "\\par}\n\\cleardoublepage"))
  end
  local show_contents = m["contents"] == nil or m["contents"] == true
  if show_contents then
    local tex = "\\markboth{}{}\n"
    if m["toc-unit"] then tex = tex .. "\\tocunit{" .. meta_latex(m["toc-unit"]) .. "}\n" end
    tex = tex .. "\\contentspage\n\\clearpage"
    front:insert(pandoc.RawBlock("latex", tex))
  end
  front:extend(doc.blocks)
  doc.blocks = front
  return doc
end

-- run Para/Div first, then Pandoc (front matter)
return {
  { Para = Para, Div = Div },
  { Pandoc = Pandoc },
}
