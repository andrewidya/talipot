import { zodResolver } from "@hookform/resolvers/zod"
import { useForm } from "react-hook-form"
import { z } from "zod"

export const searchSchema = z.object({
  query: z.string().trim().min(1, "Enter a query to search.").max(2000),
  collection_ids: z.array(z.string().uuid()).max(20),
  top_k: z.coerce.number().int().min(1).max(50),
  rerank: z.boolean(),
})

export type SearchFormInput = z.input<typeof searchSchema>
export type SearchFormValues = z.output<typeof searchSchema>

export function usePlaygroundForm() {
  return useForm<SearchFormInput, unknown, SearchFormValues>({
    resolver: zodResolver(searchSchema),
    defaultValues: {
      query: "",
      collection_ids: [],
      top_k: 8,
      rerank: false,
    },
  })
}
