local target_lang = nil

-- Match book_maker.utils.LANGUAGE_TAG: [A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*
local function is_bcp47(tag)
  if type(tag) ~= "string" or tag == "" then
    return false
  end
  if tag:sub(1, 1) == "-" or tag:sub(-1) == "-" then
    return false
  end
  local index = 0
  local pos = 1
  while pos <= #tag do
    local dash = tag:find("-", pos, true)
    local part = dash and tag:sub(pos, dash - 1) or tag:sub(pos)
    index = index + 1
    if index == 1 then
      if #part < 2 or #part > 3 or not part:match("^[A-Za-z]+$") then
        return false
      end
    else
      if #part < 2 or #part > 8 or not part:match("^[A-Za-z0-9]+$") then
        return false
      end
    end
    if not dash then
      break
    end
    pos = dash + 1
  end
  return index >= 1
end

local function read_meta(meta)
  if meta.bbm_target_lang then
    local candidate = pandoc.utils.stringify(meta.bbm_target_lang)
    if is_bcp47(candidate) then
      target_lang = candidate
    end
    meta.bbm_target_lang = nil
    return meta
  end
end

local function is_html_comment(block)
  return block.t == "RawBlock"
    and block.format == "html"
    and block.text:match("^%s*<!%-%-.*%-%->%s*$") ~= nil
end

-- Mark any `div.bbm-translation` immediately following a heading with
-- `bbm-heading-translation` and `bbm-heading-h1`..`bbm-heading-h6`, while
-- keeping `bbm-translation` and the immediate-sibling structure intact.
local function tag_heading_translations(blocks)
  local changed = false
  for i = 1, #blocks - 1 do
    local curr = blocks[i]
    if curr.t == "Header" then
      local j = i + 1
      while j <= #blocks and is_html_comment(blocks[j]) do
        j = j + 1
      end
      local next_block = blocks[j]
      if
        next_block
        and next_block.t == "Div"
        and next_block.classes:includes("bbm-translation")
      then
        local level = curr.level
        if level >= 1 and level <= 6 then
          if not next_block.classes:includes("bbm-heading-translation") then
            next_block.classes:insert("bbm-heading-translation")
            changed = true
          end
          local level_class = "bbm-heading-h" .. tostring(level)
          if not next_block.classes:includes(level_class) then
            next_block.classes:insert(level_class)
            changed = true
          end
        end
      end
    end
  end
  if changed then
    return blocks
  end
end

-- Ensure every `div.bbm-translation` carries valid BCP 47 `lang` and
-- `xml:lang`, and tag `div.bbm-translation-credit` with English.
local function normalize_div_languages(div)
  if div.classes:includes("bbm-translation") then
    local existing = div.attributes["lang"] or div.attributes["xml:lang"]
    local lang = is_bcp47(existing) and existing or target_lang
    if lang then
      div.attributes["lang"] = lang
      div.attributes["xml:lang"] = lang
    else
      div.attributes["lang"] = nil
      div.attributes["xml:lang"] = nil
    end
    return div
  elseif div.classes:includes("bbm-translation-credit") then
    div.attributes["lang"] = "en"
    div.attributes["xml:lang"] = "en"
    return div
  end
end

-- An image that stands alone in its paragraph is a figure: it gets the
-- class `bbm-figure`, which epub.css centres. Decided on Pandoc's own
-- tree, so an image inside a sentence is never touched (CSS cannot tell:
-- `p > img:only-child` ignores the text around the image).
local function mark_figures(para)
  if #para.content == 1 and para.content[1].t == "Image" then
    para.content[1].classes:insert("bbm-figure")
    return para
  end
end

-- Raw HTML is copied into the XHTML verbatim, so a void element in its
-- HTML spelling (`<br>`, which the preflight accepts and Datalab writes
-- inside table cells) leaves the document not well-formed XML. Written
-- self-closed instead; raw HTML only, so code is never touched.
local VOID = { br = true, hr = true, wbr = true }

local function close_void_html(raw)
  if raw.format ~= "html" then
    return nil
  end
  local name, rest = raw.text:match("^<%s*(%a+)(.-)/?>$")
  if name and VOID[name:lower()] then
    raw.text = "<" .. name:lower() .. rest:gsub("%s+$", "") .. " />"
    return raw
  end
end

return {
  { Meta = read_meta },
  {
    Blocks = tag_heading_translations,
    Div = normalize_div_languages,
    Para = mark_figures,
    RawInline = close_void_html,
  },
}
