import type { Profile } from "./api";
import { Soup, Sparkles } from "lucide-react";
export function Logo() {
  return (
    <div className="logo">
      <span>
        <Soup size={29} />
        <Sparkles size={15} />
      </span>
      Twiggy Genie
    </div>
  );
}
export function Fields({ profile: p }: { profile?: Profile }) {
  return (
    <>
      <label>
        Delivery address
        <input
          required
          name="address"
          maxLength={300}
          defaultValue={p?.address}
          placeholder="Flat, building and street"
        />
      </label>
      <div className="grid grid-cols-2 gap-3">
        {Object.entries({
          city: [
            "Bengaluru",
            "Mumbai",
            "Delhi",
            "Hyderabad",
            "Chennai",
            "Pune",
          ],
          diet: ["veg", "jain", "eggetarian", "nonveg"],
        }).map(([name, options]) => (
          <label key={name}>
            {name === "city" ? "City" : "Diet"}
            <select
              name={name}
              defaultValue={name === "city" ? p?.city : p?.diet}
            >
              {options.map((x) => (
                <option key={x} value={x}>
                  {{
                    veg: "Vegetarian",
                    nonveg: "Non-veg",
                    jain: "Jain",
                    eggetarian: "Eggetarian",
                  }[x] ?? x}
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>
      <label>
        Default budget (₹)
        <input
          required
          name="budget"
          type="number"
          min="1"
          max="21474836"
          defaultValue={p?.budget ?? 500}
        />
      </label>
      <fieldset>
        <legend>Allergens to exclude</legend>
        <div className="flex flex-wrap gap-2">
          {[
            "dairy",
            "egg",
            "gluten",
            "peanut",
            "shellfish",
            "soy",
            "tree_nut",
          ].map((x) => (
            <label key={x} className="chip">
              <input
                type="checkbox"
                name="allergens"
                value={x}
                defaultChecked={p?.allergens.includes(x)}
              />
              {x.replace("_", " ")}
            </label>
          ))}
        </div>
      </fieldset>
    </>
  );
}
export function preferences(data: FormData) {
  return {
    address: data.get("address"),
    budget: Number(data.get("budget")),
    allergens: data.getAll("allergens"),
    city: data.get("city"),
    diet: data.get("diet"),
  };
}
